"""Research report skeleton, read-only contract, and review search.

The human summary carries return, drawdown, and win rate. The agent JSON
carries the equity curve, factor attribution, market-state label, and
failure codes. A next-step hypothesis is filed into the outer loop as a
proposal. It is not granted here.

RSI in this module means Recursive Self-Improvement. The seed momentum
indicator is RS Index(14).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from pulsar.recursive_self_improvement.drawdown import (
    file_rsi_proposal,
    hypothesis_for,
    judge_drawdown,
)

TRIGGERS = ("experiment_complete", "decay_alert", "outer_loop_briefing")
SCHEMA = "pulsar.report.v1"


class ResearcherReadOnlyError(PermissionError):
    """The researcher contract can read reports and cannot write."""


class ReportStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir) / "reports"

    def write(self, draft: dict[str, Any], *, db: Any | None = None) -> dict[str, Any]:
        report = build_report(draft)
        judgment = judge_drawdown(
            drawdown=float(report["summary"]["drawdown"]),
            limit=float(draft.get("drawdown_limit") or 0.08),
            sharpe=_optional_float(draft.get("sharpe")),
            excess_sharpe=_optional_float(draft.get("excess_sharpe")),
            win_rate=_optional_float(draft.get("win_rate")),
        )
        hypothesis = str(
            draft.get("next_hypothesis") or hypothesis_for(judgment, report["strategy_id"])
        )
        report["rsi_verdict"] = judgment
        report["next_hypothesis"] = hypothesis
        report["triggers"] = _triggers(judgment, float(draft.get("drawdown_limit") or 0.08))
        report["proposal"] = None
        if db is not None:
            stage = file_rsi_proposal(
                db,
                sleeve_id=report["sleeve_id"],
                verdict=str(judgment["verdict"]),
                drawdown=float(report["summary"]["drawdown"]),
                hypothesis=hypothesis,
                report_id=report["report_id"],
                market_state=report["agent"]["market_state"],
                strategy_id=report["strategy_id"],
            )
            report["proposal"] = {
                "stage_id": stage.get("id"),
                "status": stage.get("status"),
                "requires_human": True,
                "granted_scopes": stage.get("granted_scopes") or [],
            }
            if "outer_loop_briefing" not in report["triggers"]:
                report["triggers"].append("outer_loop_briefing")
        detail = draft.get("mining_detail") if isinstance(draft.get("mining_detail"), dict) else None
        if detail and (detail.get("estimated") or detail.get("skipped")):
            report["agent"]["mining_detail_ref"] = self._save_mining_detail(
                str(report["report_id"]),
                detail,
            )
        self._save(report)
        return report

    def read(self, report_id: str) -> dict[str, Any]:
        path = self._path(report_id)
        if not path.is_file():
            raise KeyError(report_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def search(
        self,
        *,
        strategy_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
        market_state: str | None = None,
        db: Any | None = None,
    ) -> dict[str, Any]:
        rows = [ _review_row(item) for item in self._all() ]
        if db is not None:
            for item in db.list_research_runs(200):
                rows.append(_run_row(item))
        kept = []
        for row in rows:
            if _matches(
                row,
                strategy_id=strategy_id,
                start=start,
                end=end,
                market_state=market_state,
            ):
                kept.append(row)
        kept.sort(key=lambda row: str(row.get("created") or ""))
        return {
            "rows": kept,
            "by_strategy": _group(kept, "strategy_id"),
            "by_market_state": _group(kept, "market_state"),
        }

    def _save(self, report: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(str(report["report_id"]))
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)

    def _save_mining_detail(self, report_id: str, detail: dict[str, Any]) -> str:
        path = self._mining_detail_path(report_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return f"mining/{path.name}"

    def read_mining_detail(self, report_id: str) -> dict[str, Any] | None:
        path = self._mining_detail_path(report_id)
        if not path.is_file():
            return None
        try:
            packed = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return packed if isinstance(packed, dict) else None

    def _mining_detail_path(self, report_id: str) -> Path:
        return self.root / "mining" / f"{self._safe_id(report_id)}.json"

    def _path(self, report_id: str) -> Path:
        return self.root / f"{self._safe_id(report_id)}.json"

    def _safe_id(self, report_id: str) -> str:
        return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in report_id)

    def _all(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        rows: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("rpt_*.json")):
            try:
                rows.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return rows


class ResearcherReadOnly:
    """Read reports at three triggers. Cannot fill, grant, or write."""

    def __init__(self, store: ReportStore) -> None:
        self.store = store

    def read_at(self, trigger: str, report_id: str) -> dict[str, Any]:
        if trigger not in TRIGGERS:
            raise ValueError("只读契约只有实验完成、衰减告警、外环简报三个时点")
        report = self.store.read(report_id)
        visible = trigger in (report.get("triggers") or [])
        summary = report.get("summary") if visible else None
        agent = report.get("agent") if visible else None
        mining = None
        if visible:
            mining = (summary or {}).get("mining") or (agent or {}).get("mining_summary")
        return {
            "ok": visible,
            "trigger": trigger,
            "writable": False,
            "reason": None if visible else "not_at_trigger",
            "summary": summary,
            "agent": agent,
            "proposal": report.get("proposal") if visible else None,
            "mining": mining,
            "next_hypothesis": report.get("next_hypothesis") if visible else None,
        }

    def list_at(self, trigger: str) -> list[dict[str, Any]]:
        if trigger not in TRIGGERS:
            raise ValueError("只读契约只有实验完成、衰减告警、外环简报三个时点")
        found: list[dict[str, Any]] = []
        for report in self.store._all():
            if trigger in (report.get("triggers") or []):
                found.append(self.read_at(trigger, str(report["report_id"])))
        return found

    def write_report(self, *_args: Any, **_kwargs: Any) -> None:
        raise ResearcherReadOnlyError("研究员只读，不能写报告。")

    def grant(self, *_args: Any, **_kwargs: Any) -> None:
        raise ResearcherReadOnlyError("研究员只读，不能准许。")

    def place_order(self, *_args: Any, **_kwargs: Any) -> None:
        raise ResearcherReadOnlyError("研究员只读，不能写模拟簿。")


def build_report(draft: dict[str, Any]) -> dict[str, Any]:
    total_return = float(draft.get("total_return") or 0.0)
    if draft.get("drawdown") is not None:
        drawdown = float(draft["drawdown"])
    else:
        drawdown = float(draft.get("max_drawdown") or 0.0)
    win_rate = _optional_float(draft.get("win_rate"))
    market_state = str(draft.get("market_state") or "unknown")
    created = str(draft.get("created") or datetime.now(timezone.utc).isoformat())
    equity = list(draft.get("equity_curve") or [])
    attribution = list(draft.get("factor_attribution") or [])
    failures = [str(code) for code in (draft.get("failure_codes") or [])]
    mining_summary = draft.get("mining_summary") if isinstance(draft.get("mining_summary"), dict) else None
    mining_estimate = draft.get("mining_estimate") if isinstance(draft.get("mining_estimate"), dict) else None
    if mining_estimate:
        mining_estimate = {
            key: value
            for key, value in mining_estimate.items()
            if key not in {"estimated", "skipped", "fetched"}
        }
    win_text = _win_rate_text(win_rate)
    if mining_summary and mining_summary.get("source") == "mining_universe_as_of":
        text = _mining_channel_text(mining_summary, win_text)
        text += (
            f" 挖因子宽样本 as_of {mining_summary.get('as_of')}，"
            f"取名单 {int(mining_summary.get('n') or 0)}，"
            f"估计 {int(mining_summary.get('estimated_n') or 0)}，"
            f"跳过 {int(mining_summary.get('skipped_n') or 0)}。"
        )
    else:
        text = f"收益 {total_return:.2%}，回撤 {drawdown:.2%}，{win_text}。"
    return {
        "schema": SCHEMA,
        "report_id": str(draft.get("report_id") or ("rpt_" + uuid4().hex[:12])),
        "strategy_id": str(draft.get("strategy_id") or ""),
        "sleeve_id": str(draft.get("sleeve_id") or ""),
        "snapshot_id": draft.get("snapshot_id"),
        "created": created,
        "summary": {
            "return": total_return,
            "drawdown": drawdown,
            "win_rate": win_rate,
            "text": text,
            "mining": mining_summary,
        },
        "agent": {
            "equity_curve": equity,
            "factor_attribution": attribution,
            "market_state": market_state,
            "failure_codes": failures,
            "mining_estimate": mining_estimate,
            "mining_source": (mining_summary or {}).get("source")
            or (mining_estimate or {}).get("source"),
        },
    }


def market_state_from_metrics(metrics: dict[str, Any]) -> str:
    labeled = str(metrics.get("market_state") or "").strip()
    if labeled:
        return labeled
    total_return = float(metrics.get("total_return") or 0.0)
    drawdown = float(metrics.get("max_drawdown") or metrics.get("drawdown") or 0.0)
    if drawdown >= 0.2 and total_return <= 0:
        return "stress"
    if total_return >= 0.08 and drawdown < 0.12:
        return "trend"
    if abs(total_return) < 0.04:
        return "range"
    return "mixed"


def drawdown_limit_for_sleeve(sleeve_id: str, settings: Any | None = None) -> float:
    from pulsar.sleeves import SLEEVE_BY_ID

    sleeve = SLEEVE_BY_ID.get(sleeve_id)
    if settings is not None:
        if sleeve and sleeve.asset_class == "us_future":
            return float(settings.pulsar_futures_max_drawdown_pct)
        return float(settings.pulsar_spot_max_drawdown_pct)
    if sleeve and sleeve.asset_class == "us_future":
        return 0.05
    return 0.08


def mining_walk_hypothesis(
    judgment: dict[str, Any],
    strategy_id: str,
    mining_summary: dict[str, Any] | None,
) -> str | None:
    """Next-round suggestion for a wide-sample filing. Does not grant it."""

    if not mining_summary or mining_summary.get("source") != "mining_universe_as_of":
        return None
    by_channel = mining_summary.get("by_channel") if isinstance(mining_summary.get("by_channel"), dict) else {}
    five = by_channel.get("five_year") if isinstance(by_channel.get("five_year"), dict) else {}
    short = by_channel.get("short_paper") if isinstance(by_channel.get("short_paper"), dict) else {}
    base = hypothesis_for(judgment, strategy_id)
    return (
        f"{strategy_id} 宽样本估计已落盘。"
        f"五年通道 {int(five.get('estimated_n') or 0)} 只，"
        f"隔离纸面 {int(short.get('estimated_n') or 0)} 只，分开签署。"
        f"{base}"
        "宽样本赢家不自动晋级。"
    )


def file_mining_walk_proposal(
    db: Any,
    *,
    sleeve_id: str,
    drawdown: float,
    verdict: str,
    hypothesis: str,
    report_id: str | None,
    market_state: str | None = None,
) -> dict[str, Any]:
    """One outer-loop filing for the frozen local-daily walk. Status stays proposed."""

    return file_rsi_proposal(
        db,
        sleeve_id=sleeve_id,
        verdict=verdict,
        drawdown=drawdown,
        hypothesis=hypothesis,
        report_id=report_id,
        market_state=market_state,
        strategy_id="wide_sample_mining",
    )


def file_from_metrics(
    data_dir: Path | None,
    db: Any,
    metrics: dict[str, Any],
    *,
    strategy_id: str,
    sleeve_id: str,
    reasons: list[str] | None = None,
    settings: Any | None = None,
) -> dict[str, Any] | None:
    """Write a report from a real research or backtest metric dict.

    Recursive Self-Improvement reads the drawdown and files a proposal.
    This does not halt the backtest, sandbox, or paper walk.
    """

    if data_dir is None:
        return None
    packed = dict(metrics or {})
    if reasons:
        packed["reasons"] = list(reasons)
    draft = report_from_backtest_metrics(
        packed,
        strategy_id=strategy_id,
        sleeve_id=sleeve_id,
        market_state=market_state_from_metrics(packed),
        snapshot_id=packed.get("snapshot_id"),
    )
    draft["drawdown_limit"] = drawdown_limit_for_sleeve(sleeve_id, settings)
    wide = (
        isinstance(draft.get("mining_summary"), dict)
        and draft["mining_summary"].get("source") == "mining_universe_as_of"
    )
    if not wide:
        if packed.get("sharpe") is not None:
            draft["sharpe"] = packed.get("sharpe")
        if packed.get("excess_sharpe") is not None:
            draft["excess_sharpe"] = packed.get("excess_sharpe")
        if packed.get("win_rate") is not None:
            draft["win_rate"] = packed.get("win_rate")
    filed = ReportStore(Path(data_dir)).write(draft, db=db)
    if filed is not None:
        from pulsar.research.experiments import register_from_report

        register_from_report(data_dir, filed)
    return filed


def report_from_backtest_metrics(
    metrics: dict[str, Any],
    *,
    strategy_id: str,
    sleeve_id: str,
    market_state: str,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    """Map an existing backtest metric dict onto the report draft fields."""

    packet = metrics.get("packet") if isinstance(metrics.get("packet"), dict) else {}
    curves = packet.get("curves") if isinstance(packet.get("curves"), dict) else {}
    equity = metrics.get("equity_curve") or curves.get("equity") or []
    reasons = metrics.get("reasons") or packet.get("reasons") or []
    legs = metrics.get("factor_legs") or packet.get("factor_legs") or []
    attribution = []
    for leg in legs:
        if not isinstance(leg, dict):
            continue
        attribution.append(
            {
                "factor_id": leg.get("factor_id"),
                "contribution": leg.get("total_return"),
            }
        )
    from pulsar.research.mining_eval import compact_mining_estimate, mining_estimate_detail, mining_estimate_summary

    mining = metrics.get("mining_estimate") if isinstance(metrics.get("mining_estimate"), dict) else None
    detail = (
        metrics.get("mining_estimate_detail")
        if isinstance(metrics.get("mining_estimate_detail"), dict)
        else None
    )
    mining_summary = None
    if mining is not None:
        if mining.get("estimated") or mining.get("skipped") or mining.get("fetched"):
            if detail is None:
                detail = mining_estimate_detail(mining)
            mining = compact_mining_estimate(mining)
        mining_summary = mining.get("summary") if isinstance(mining.get("summary"), dict) else None
        if mining_summary is None:
            mining_summary = mining_estimate_summary(mining)
    total_return = metrics.get("total_return") or 0.0
    drawdown = metrics.get("max_drawdown") or 0.0
    win_rate = metrics.get("win_rate")
    sharpe = metrics.get("sharpe")
    labeled = market_state
    if mining_summary and mining_summary.get("source") == "mining_universe_as_of":
        five = _channel_block(mining_summary, "five_year")
        if int(five.get("estimated_n") or 0) > 0:
            if five.get("mean_total_return") is not None:
                total_return = five["mean_total_return"]
            if five.get("mean_drawdown") is not None:
                drawdown = five["mean_drawdown"]
            win_rate = five.get("mean_win_rate")
            if five.get("mean_sharpe") is not None:
                sharpe = five["mean_sharpe"]
            labeled = market_state_from_metrics(
                {"total_return": total_return, "max_drawdown": drawdown}
            )
        else:
            win_rate = None
    return {
        "strategy_id": strategy_id,
        "sleeve_id": sleeve_id,
        "snapshot_id": snapshot_id,
        "market_state": labeled,
        "total_return": total_return,
        "drawdown": drawdown,
        "win_rate": win_rate,
        "sharpe": sharpe,
        "excess_sharpe": metrics.get("excess_sharpe"),
        "equity_curve": list(equity),
        "factor_attribution": attribution,
        "failure_codes": [str(code) for code in reasons],
        "mining_estimate": mining,
        "mining_summary": mining_summary,
        "mining_detail": detail,
    }


def _triggers(judgment: dict[str, Any], limit: float) -> list[str]:
    triggers = ["experiment_complete"]
    verdict = str(judgment.get("verdict") or "")
    drawdown = float(judgment.get("drawdown") or 0.0)
    decay = verdict in {"parameter_aging", "factor_failure", "stop"}
    if decay or (limit > 0 and drawdown >= limit):
        triggers.append("decay_alert")
    return triggers


def _review_row(report: dict[str, Any]) -> dict[str, Any]:
    summary = report.get("summary") or {}
    agent = report.get("agent") or {}
    mining = summary.get("mining") if isinstance(summary.get("mining"), dict) else {}
    return {
        "source": "report",
        "id": report.get("report_id"),
        "strategy_id": report.get("strategy_id"),
        "created": report.get("created"),
        "market_state": agent.get("market_state") or "unknown",
        "total_return": summary.get("return"),
        "drawdown": summary.get("drawdown"),
        "win_rate": summary.get("win_rate"),
        "failure_codes": list(agent.get("failure_codes") or []),
        "rsi_verdict": (report.get("rsi_verdict") or {}).get("verdict"),
        "rsi_label": (report.get("rsi_verdict") or {}).get("label"),
        "mining_source": mining.get("source") or agent.get("mining_source"),
        "mining_as_of": mining.get("as_of"),
        "mining_n": mining.get("n"),
        "mining_fetched_n": mining.get("fetched_n"),
        "mining_estimated_n": mining.get("estimated_n"),
        "mining_skipped_n": mining.get("skipped_n"),
        "universe_kind": mining.get("universe_kind"),
    }


def _run_row(row: dict[str, Any]) -> dict[str, Any]:
    summary = row.get("summary") if isinstance(row.get("summary"), dict) else {}
    mining = summary.get("mining_estimate") if isinstance(summary.get("mining_estimate"), dict) else {}
    if not mining:
        mining = summary.get("mining") if isinstance(summary.get("mining"), dict) else {}
    estimates = summary.get("mining_estimates") if isinstance(summary.get("mining_estimates"), list) else []
    if not mining and estimates:
        first = estimates[0] if isinstance(estimates[0], dict) else {}
        mining = first
    return {
        "source": "research_run",
        "id": row.get("id"),
        "strategy_id": (
            summary.get("strategy_id")
            or summary.get("factor_id")
            or summary.get("asteroid_id")
        ),
        "created": row.get("created"),
        "market_state": summary.get("market_state") or "unknown",
        "total_return": summary.get("total_return"),
        "drawdown": summary.get("max_drawdown") or summary.get("drawdown"),
        "win_rate": summary.get("win_rate"),
        "failure_codes": list(summary.get("failure_codes") or summary.get("reasons") or []),
        "mining_source": mining.get("source"),
        "mining_as_of": mining.get("as_of"),
        "mining_n": mining.get("n"),
        "mining_fetched_n": mining.get("fetched_n"),
        "mining_estimated_n": mining.get("estimated_n"),
        "mining_skipped_n": mining.get("skipped_n"),
        "universe_kind": mining.get("universe_kind"),
    }


def _matches(
    row: dict[str, Any],
    *,
    strategy_id: str | None,
    start: str | None,
    end: str | None,
    market_state: str | None,
) -> bool:
    if strategy_id and row.get("strategy_id") != strategy_id:
        return False
    if market_state and row.get("market_state") != market_state:
        return False
    created = str(row.get("created") or "")
    if start and created < start:
        return False
    if end and created > end:
        return False
    return True


def _group(rows: list[dict[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = str(row.get(key) or "unknown")
        bucket = groups.setdefault(name, {"n": 0, "returns": []})
        bucket["n"] += 1
        value = row.get("total_return")
        if isinstance(value, (int, float)):
            bucket["returns"].append(float(value))
    out: dict[str, dict[str, Any]] = {}
    for name, bucket in groups.items():
        values: list[float] = bucket["returns"]
        out[name] = {
            "n": bucket["n"],
            "mean_return": (sum(values) / len(values)) if values else None,
        }
    return out


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _win_rate_text(win_rate: float | None) -> str:
    if win_rate is None:
        return "胜率未计算"
    return f"胜率 {float(win_rate):.2%}"


def _pct_text(value: Any) -> str:
    number = _optional_float(value)
    if number is None:
        return "未计算"
    return f"{number:.2%}"


def _channel_block(mining_summary: dict[str, Any] | None, channel: str) -> dict[str, Any]:
    by_channel = mining_summary.get("by_channel") if isinstance((mining_summary or {}).get("by_channel"), dict) else {}
    row = by_channel.get(channel)
    return row if isinstance(row, dict) else {}


def _mining_channel_text(mining_summary: dict[str, Any], win_text: str) -> str:
    five = _channel_block(mining_summary, "five_year")
    short = _channel_block(mining_summary, "short_paper")
    bits: list[str] = []
    if five:
        bits.append(
            f"五年通道 {int(five.get('estimated_n') or 0)} 只，"
            f"平均收益 {_pct_text(five.get('mean_total_return'))}，"
            f"平均回撤 {_pct_text(five.get('mean_drawdown'))}"
        )
    if short:
        bits.append(
            f"隔离纸面 {int(short.get('estimated_n') or 0)} 只，"
            f"平均收益 {_pct_text(short.get('mean_total_return'))}，"
            "分开签署"
        )
    if not bits:
        bits.append("宽样本通道尚无估计")
    return "。".join(bits) + f"。{win_text}。"
