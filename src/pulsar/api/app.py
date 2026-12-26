from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

from fastapi import Body, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

STATIC_DIR = Path(__file__).resolve().parent / "static"

from pulsar import __version__
from pulsar.agents.coaching import public_row as coaching_public
from pulsar.config import LIVE_CONFIRM_PHRASE
from pulsar.mcp_server import mcp_call, mcp_manifest
from pulsar.ports.market import Order
from pulsar.research.rsi.formula import factor_catalog
from pulsar.runtime import Runtime, build_runtime
from pulsar.sleeves import SLEEVE_BY_ID

_runtime: Runtime | None = None


class ChatIn(BaseModel):
    message: str
    asteroid_id: str | None = None
    session_id: str | None = None
    model: str | None = None


class SessionIn(BaseModel):
    title: str | None = None
    model: str | None = None


class MemoryIn(BaseModel):
    title: str | None = None
    body: str


class CoachingIn(BaseModel):
    kind: str = "process"
    body: str
    status: str | None = None


class CoachingPatch(BaseModel):
    status: str


class CapabilityIn(BaseModel):
    grant_id: str | None = None
    scopes: list[str] | None = None


class WatchIn(BaseModel):
    sleeve_id: str | None = None
    symbol: str


class WatchOrderIn(BaseModel):
    sleeve_id: str
    symbols: list[str]
    allow_seed: bool = False


class SputnikIntelIn(BaseModel):
    sleeve_id: str | None = None
    symbol: str | None = None
    kind: str
    title: str
    body: str
    source: str
    published_at: str | None = None


class KillIn(BaseModel):
    reason: str = "api"


class OrderIn(BaseModel):
    market_id: str
    symbol: str
    side: str
    quantity: float
    factor_id: str | None = None


class SandboxIn(BaseModel):
    asteroid_id: str | None = None
    sleeve_id: str | None = None


class SandboxResetIn(BaseModel):
    confirmed: bool = False
    reason: str = ""
    sleeve_id: str | None = None
    asteroid_id: str | None = None


class McpIn(BaseModel):
    tool: str
    arguments: dict[str, Any] = {}


class ImproveIn(BaseModel):
    mode: str = "thrifty"
    sleeve_id: str | None = None


class ResearchIn(BaseModel):
    asteroid_id: str | None = None
    sleeve_id: str | None = None


class ExploreDslIn(BaseModel):
    sleeve_id: str
    expr: str
    hypothesis: str = ""
    symbol: str | None = None
    entry: float = 0.5
    exit: float = 0.0
    zscore_window: int = 60
    hold: bool = True
    as_of: str | None = None
    dsr_min: float = 0.95


class ScreenUniverseIn(BaseModel):
    sleeve_id: str
    expr: str
    hypothesis: str = ""
    sample_size: int = 15
    mode: str = "stratified"
    symbols: list[str] | None = None
    exclude_watchlist: bool = False
    entry: float = 0.5
    exit: float = 0.0
    zscore_window: int = 60
    hold: bool = True
    as_of: str | None = None
    dsr_min: float = 0.95


class WarehouseMaintainIn(BaseModel):
    action: str
    sleeve_id: str | None = None
    symbols: list[str] | None = None
    limit_symbols: int = 20


class GrokbotIn(BaseModel):
    asteroid_id: str
    kind: str = "research"


class AsteroidPatch(BaseModel):
    name: str | None = None
    hypothesis: str | None = None
    pinned: bool | None = None
    style: str | None = None
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    factor_ids: list[str] | None = None


class BacktestIn(BaseModel):
    window: str | None = None
    start: str | None = None
    end: str | None = None
    style: str | None = None
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None


class AsteroidCompose(BaseModel):
    sleeve_id: str
    factor_ids: list[str]
    name: str | None = None
    style: str = "conservative"
    stop_loss_pct: float | None = None
    take_profit_pct: float | None = None
    hypothesis: str | None = None


class DustImportIn(BaseModel):
    text: str
    sleeve_id: str
    source: str | None = None


class DustComposeIn(BaseModel):
    text: str
    sleeve_id: str | None = None


class DustFetchIn(BaseModel):
    url: str
    sleeve_id: str


class DustCompleteIn(BaseModel):
    text: str
    source: str | None = None


class DustPromoteIn(BaseModel):
    origin: str | None = "spinning"


class LlmIn(BaseModel):
    provider: str
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None
    models: list[Any] | None = None
    activate: bool = True
    routing: dict[str, Any] | None = None


class LlmActiveIn(BaseModel):
    ref: str | None = None
    model: str | None = None
    session_id: str | None = None


class LlmRoutingIn(BaseModel):
    fast: str | None = None
    reasoning: str | None = None
    auto_subagent: bool | None = None


class RollbackIn(BaseModel):
    sleeve_id: str
    version: int


class SelfImproveIn(BaseModel):
    mode: str = "global"
    sleeve_id: str | None = None


class SelfImproveGrantIn(BaseModel):
    scopes: list[str] | None = None


class SelfImproveScheduleIn(BaseModel):
    enabled: bool | None = None
    paused: bool | None = None
    interval_seconds: int | None = None
    standing_scopes: list[str] | None = None


class GoalActionIn(BaseModel):
    live: bool = False
    replay_from: str | None = None
    start_ts: str | None = None


class ReconcileRunIn(BaseModel):
    sleeve_id: str | None = None
    window_fills: int = 50


def get_runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        _runtime = build_runtime()
    return _runtime


def create_app(runtime: Runtime | None = None) -> FastAPI:
    global _runtime
    if runtime is not None:
        _runtime = runtime
    app = FastAPI(title="Pulsar", version=__version__, description="Paper-first wealth agent")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def _start_self_improve_clock() -> None:
        get_runtime().ensure_self_improve_clock()

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html",
            headers={"Cache-Control": "no-store, max-age=0"},
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        rt = get_runtime()
        settings = rt.settings
        return {
            "ok": True,
            "version": __version__,
            "live_enabled": settings.live_enabled(),
            "decision_backend": rt.decision.backend,
            "remote_tape": settings.pulsar_remote_tape,
            "ibkr_enabled": settings.ibkr_enabled,
            "binance_testnet": settings.binance_testnet,
            "has_binance_keys": bool(settings.binance_api_key and settings.binance_api_secret),
        }

    @app.get("/v1/venues")
    def venues() -> dict[str, Any]:
        return {"venues": get_runtime().venue_status(force=True)}

    @app.get("/v1/overview")
    def overview(session_id: str | None = None) -> dict[str, Any]:
        return get_runtime().overview(session_id=session_id)

    @app.get("/v1/llm")
    def llm_settings() -> dict[str, Any]:
        return get_runtime().llm_form()

    @app.post("/v1/llm/models")
    def llm_models(payload: Annotated[LlmIn, Body()]) -> dict[str, Any]:
        return get_runtime().list_models(payload.model_dump())

    @app.put("/v1/llm")
    def save_llm_settings(payload: Annotated[LlmIn, Body()]) -> dict[str, Any]:
        saved = get_runtime().save_llm(payload.model_dump())
        if not saved.get("ok"):
            raise HTTPException(status_code=400, detail=saved.get("reason") or "invalid_llm")
        return saved

    @app.put("/v1/llm/active")
    def switch_llm_active(payload: Annotated[LlmActiveIn, Body()]) -> dict[str, Any]:
        target_ref = payload.ref if payload.ref is not None else (payload.model or "")
        switched = get_runtime().switch_active_llm(target_ref, session_id=payload.session_id)
        if not switched.get("ok"):
            raise HTTPException(status_code=400, detail=switched.get("reason") or "switch_failed")
        return switched

    @app.put("/v1/llm/routing")
    def save_llm_routing(payload: Annotated[LlmRoutingIn, Body()]) -> dict[str, Any]:
        saved = get_runtime().save_llm_routing(payload.model_dump(exclude_none=True))
        if not saved.get("ok"):
            raise HTTPException(status_code=400, detail=saved.get("reason") or "invalid_routing_ref")
        return saved

    @app.delete("/v1/llm/profiles/{provider}")
    def delete_llm_profile(provider: str) -> dict[str, Any]:
        deleted = get_runtime().delete_llm_profile(provider)
        if not deleted.get("ok"):
            reason = str(deleted.get("reason") or "delete_failed")
            status = 404 if reason == "profile_not_found" else 400
            raise HTTPException(status_code=status, detail=reason)
        return deleted

    @app.get("/v1/llm/usage")
    def llm_usage(days: int = 7) -> dict[str, Any]:
        return get_runtime().llm_usage(days=days)

    @app.get("/v1/ui")
    def ui() -> dict[str, Any]:
        return {
            "modes": ["pulse", "spinning"],
            "default": "pulse",
            "currencies": ["USD", "CNY"],
            "default_currency": "USD",
        }

    @app.get("/v1/replay")
    def replay_index() -> dict[str, Any]:
        return get_runtime().replay_index()

    @app.get("/v1/replay/{run_id}")
    def replay_run(run_id: str) -> dict[str, Any]:
        payload = get_runtime().replay(run_id)
        if not payload.get("ok"):
            raise HTTPException(status_code=404, detail=payload.get("reason") or "unknown_run")
        return payload

    @app.get("/v1/harness")
    def harness(sleeve_id: str | None = None) -> dict[str, Any]:
        return {"items": get_runtime().harness_status(sleeve_id)}

    @app.post("/v1/harness/rollback")
    def harness_rollback(payload: Annotated[RollbackIn, Body()]) -> dict[str, Any]:
        return get_runtime().rollback_harness(payload.sleeve_id, payload.version)

    @app.post("/v1/improve")
    def improve(payload: Annotated[ImproveIn, Body()]) -> dict[str, Any]:
        return get_runtime().improve(mode=payload.mode, sleeve_id=payload.sleeve_id)

    @app.get("/v1/self-improve")
    def self_improve(stage_id: str | None = None) -> dict[str, Any]:
        return get_runtime().self_improve_public(stage_id)

    @app.post("/v1/self-improve")
    def propose_self_improve(payload: Annotated[SelfImproveIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or SelfImproveIn()
        return get_runtime().propose_self_improve(body.mode, body.sleeve_id)

    @app.patch("/v1/self-improve/schedule")
    def patch_self_improve_schedule(payload: Annotated[SelfImproveScheduleIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or SelfImproveScheduleIn()
        fields = body.model_dump(exclude_none=True)
        return get_runtime().patch_self_improve_schedule(fields)

    @app.post("/v1/self-improve/tick")
    def tick_self_improve(force: bool = False) -> dict[str, Any]:
        return get_runtime().tick_self_improve_schedule(force=force)

    @app.get("/v1/self-improve/{stage_id}")
    def self_improve_stage(stage_id: str) -> dict[str, Any]:
        payload = get_runtime().self_improve_public(stage_id)
        if not payload.get("stage"):
            raise HTTPException(status_code=404, detail="unknown_stage")
        return payload

    @app.post("/v1/self-improve/{stage_id}/grant")
    def grant_self_improve(
        stage_id: str, payload: Annotated[SelfImproveGrantIn | None, Body()] = None
    ) -> dict[str, Any]:
        body = payload or SelfImproveGrantIn()
        result = get_runtime().grant_self_improve(stage_id, body.scopes)
        if not result.get("ok"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "grant_failed")
        return result

    @app.post("/v1/self-improve/{stage_id}/run")
    def run_self_improve(stage_id: str) -> dict[str, Any]:
        result = get_runtime().run_self_improve(stage_id)
        if not result.get("ok") and not result.get("interrupted"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "run_failed")
        return result

    @app.post("/v1/self-improve/{stage_id}/start")
    def start_self_improve(
        stage_id: str, payload: Annotated[SelfImproveGrantIn | None, Body()] = None
    ) -> dict[str, Any]:
        body = payload or SelfImproveGrantIn()
        result = get_runtime().grant_and_run_self_improve(stage_id, body.scopes)
        if not result.get("ok") and not result.get("interrupted"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "start_failed")
        return result

    @app.post("/v1/self-improve/{stage_id}/dismiss")
    def dismiss_self_improve(stage_id: str) -> dict[str, Any]:
        result = get_runtime().dismiss_self_improve(stage_id)
        if not result.get("ok"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "dismiss_failed")
        return result

    @app.post("/v1/self-improve/{stage_id}/resume")
    def resume_self_improve(stage_id: str, drain: bool = False) -> dict[str, Any]:
        result = get_runtime().resume_self_improve(stage_id, drain=drain)
        if not result.get("ok") and not result.get("interrupted"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "resume_failed")
        return result

    @app.get("/v1/runs")
    def list_runs(
        status: str | None = None,
        kind: str | None = None,
        limit: int = 30,
    ) -> dict[str, Any]:
        return get_runtime().list_runs(status=status, kind=kind, limit=limit)

    @app.get("/v1/runs/{run_id}")
    def get_run(run_id: str) -> dict[str, Any]:
        result = get_runtime().get_run(run_id)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_run")
        return result

    @app.post("/v1/self-improve/{stage_id}/cancel")
    def cancel_self_improve(stage_id: str) -> dict[str, Any]:
        result = get_runtime().cancel_self_improve(stage_id)
        if not result.get("ok"):
            status = 404 if result.get("reason") == "unknown_stage" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "cancel_failed")
        return result

    @app.post("/v1/self-improve/{stage_id}/ack")
    def ack_self_improve(stage_id: str) -> dict[str, Any]:
        return get_runtime().ack_self_improve(stage_id)

    @app.get("/v1/asteroids")
    def asteroids() -> dict[str, Any]:
        rt = get_runtime()
        all_rows = rt.list_asteroids(include_hidden=True)
        visible = [row for row in all_rows if not row.get("hidden")]
        hidden = [row for row in all_rows if row.get("hidden")]
        n = len(hidden)
        return {
            "asteroids": visible,
            "asteroids_hidden": hidden,
            "asteroids_hidden_n": n,
            "asteroids_hidden_note": (
                f"{n} 颗已经收起：没赢过现在最好的，或和已经失败的太像。" if n else ""
            ),
            "factor_catalog": factor_catalog(),
        }

    @app.get("/v1/asteroids/{asteroid_id}")
    def asteroid(asteroid_id: str) -> dict[str, Any]:
        payload = get_runtime().get_asteroid(asteroid_id)
        if not payload.get("ok"):
            raise HTTPException(status_code=404, detail=payload.get("reason") or "unknown_asteroid")
        return payload

    @app.post("/v1/dust/import")
    def dust_import(payload: Annotated[DustImportIn, Body()]) -> dict[str, Any]:
        return get_runtime().import_dust(payload.text, payload.sleeve_id, payload.source, origin="spinning")

    @app.post("/v1/research/explore-dsl")
    def research_explore_dsl(payload: Annotated[ExploreDslIn, Body()]) -> dict[str, Any]:
        return get_runtime().explore_alpha_dsl(
            sleeve_id=payload.sleeve_id,
            expr=payload.expr,
            hypothesis=payload.hypothesis,
            symbol=payload.symbol,
            entry=payload.entry,
            exit=payload.exit,
            zscore_window=payload.zscore_window,
            hold=payload.hold,
            as_of=payload.as_of,
            dsr_min=payload.dsr_min,
        )

    @app.post("/v1/research/screen")
    def research_screen(payload: Annotated[ScreenUniverseIn, Body()]) -> dict[str, Any]:
        return get_runtime().screen_universe_alpha(
            sleeve_id=payload.sleeve_id,
            expr=payload.expr,
            hypothesis=payload.hypothesis,
            sample_size=payload.sample_size,
            mode=payload.mode,
            symbols=payload.symbols,
            exclude_watchlist=payload.exclude_watchlist,
            entry=payload.entry,
            exit=payload.exit,
            zscore_window=payload.zscore_window,
            hold=payload.hold,
            as_of=payload.as_of,
            dsr_min=payload.dsr_min,
        )

    @app.get("/v1/research/lineage")
    def research_lineage(
        sleeve_id: str | None = None,
        run_id: str | None = None,
        passed_only: bool = False,
        limit: int = 30,
    ) -> dict[str, Any]:
        rt = get_runtime()
        rows = rt.db.list_experiment_lineage(
            sleeve_id=sleeve_id,
            run_id=run_id,
            passed_only=passed_only,
            limit=limit,
        )
        hyps = rt.db.list_research_hypotheses(sleeve_id=sleeve_id, run_id=run_id, limit=limit)
        return {
            "ok": True,
            "sleeve_id": sleeve_id,
            "lineage": rows,
            "hypotheses": hyps,
            "count": len(rows),
        }

    @app.get("/v1/portfolio/{sleeve_id}")
    def portfolio_summary(sleeve_id: str, style: str = "conservative") -> dict[str, Any]:
        result = get_runtime().portfolio_risk_summary(sleeve_id, style=style)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_sleeve")
        return result

    @app.get("/v1/datawarehouse/features")
    def datawarehouse_features(sleeve_id: str | None = None) -> dict[str, Any]:
        rt = get_runtime()
        from pulsar.sleeves import SLEEVE_BY_ID

        if sleeve_id:
            if sleeve_id not in SLEEVE_BY_ID:
                raise HTTPException(status_code=404, detail="unknown_sleeve")
            return {
                "ok": True,
                "sleeve_id": sleeve_id,
                "features": rt.db.feature_coverage(sleeve_id),
            }
        by_sleeve = {sid: rt.db.feature_coverage(sid) for sid in SLEEVE_BY_ID}
        return {"ok": True, "by_sleeve": by_sleeve}

    @app.get("/v1/datawarehouse/audit")
    def datawarehouse_audit(sleeve_id: str | None = None) -> dict[str, Any]:
        result = get_runtime().warehouse_audit(sleeve_id=sleeve_id)
        if not result.get("ok") and result.get("reason") == "unknown_sleeve":
            raise HTTPException(status_code=404, detail="unknown_sleeve")
        return result

    @app.post("/v1/datawarehouse/maintain")
    def datawarehouse_maintain(payload: Annotated[WarehouseMaintainIn, Body()]) -> dict[str, Any]:
        result = get_runtime().maintain_warehouse(
            action=payload.action,
            sleeve_id=payload.sleeve_id,
            symbols=payload.symbols,
            limit_symbols=payload.limit_symbols,
        )
        if not result.get("ok") and result.get("reason") in {"unknown_action", "unknown_sleeve"}:
            raise HTTPException(status_code=400, detail=result.get("reason"))
        return result

    @app.get("/v1/ml/backends")
    def ml_backends() -> dict[str, Any]:
        return get_runtime().ml_backends()

    @app.get("/v1/evals/latest")
    def evals_latest(layer: str | None = None) -> dict[str, Any]:
        return get_runtime().latest_agent_evals(layer=layer)

    @app.post("/v1/evals/run")
    def evals_run(suite: str | None = None, layer: str = "kernel") -> dict[str, Any]:
        return get_runtime().run_agent_evals(suites=suite, layer=layer, persist=True)

    @app.get("/v1/execution/oms")
    def execution_oms(sleeve_id: str = "crypto_spot", limit: int = 40) -> dict[str, Any]:
        result = get_runtime().oms_execution_status(sleeve_id, limit=limit)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_sleeve")
        return result

    @app.get("/v1/execution/reconcile")
    def execution_reconcile(sleeve_id: str = "crypto_spot", limit: int = 20) -> dict[str, Any]:
        if sleeve_id not in SLEEVE_BY_ID:
            raise HTTPException(status_code=404, detail="unknown_sleeve")
        rt = get_runtime()
        from pulsar.execution import slippage_drift_report

        events = rt.db.list_reconciliation_events(sleeve_id, limit=max(1, int(limit or 20)))
        slip = slippage_drift_report(rt, sleeve_id)
        return {
            "ok": True,
            "sleeve_id": sleeve_id,
            "latest": events[0] if events else None,
            "events": events,
            "count": len(events),
            "slippage_drift": slip,
            "ledger_modified": False,
            "venue_touched": False,
            "live_enabled": bool(rt.settings.live_enabled()),
        }

    @app.post("/v1/execution/reconcile/run")
    def execution_reconcile_run(
        sleeve_id: str | None = None,
        payload: Annotated[ReconcileRunIn | None, Body()] = None,
    ) -> dict[str, Any]:
        body = payload or ReconcileRunIn()
        eff_sleeve = (body.sleeve_id or sleeve_id or "crypto_spot").strip()
        result = get_runtime().reconcile_and_slippage_check(
            eff_sleeve,
            window_fills=body.window_fills,
            trip_kill_on_critical=False,
        )
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_sleeve")
        return result

    @app.get("/v1/execution/readiness")
    def execution_readiness(
        sleeve_id: str | None = None,
        canary_alloc_pct: float = 0.02,
    ) -> dict[str, Any]:
        result = get_runtime().canary_readiness_check(
            sleeve_id=sleeve_id,
            canary_alloc_pct=canary_alloc_pct,
        )
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_sleeve")
        return result

    @app.post("/v1/sandbox/reset")
    def sandbox_reset(payload: Annotated[SandboxResetIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or SandboxResetIn()
        result = get_runtime().reset_second_sandbox_manual(
            sleeve_id=body.sleeve_id,
            asteroid_id=body.asteroid_id,
            reason=body.reason,
            confirmed=body.confirmed,
            origin="manual_api",
        )
        if result.get("reason") == "unknown_sleeve":
            raise HTTPException(status_code=404, detail="unknown_sleeve")
        return result

    @app.post("/v1/dust/compose")
    def dust_compose(payload: Annotated[DustComposeIn, Body()]) -> dict[str, Any]:
        return get_runtime().compose_dust(payload.text, payload.sleeve_id)

    @app.post("/v1/dust/fetch")
    def dust_fetch(payload: Annotated[DustFetchIn, Body()]) -> dict[str, Any]:
        return get_runtime().fetch_dust_link(payload.url, payload.sleeve_id)

    @app.post("/v1/dust/{dust_id}/complete")
    def dust_complete(dust_id: str, payload: Annotated[DustCompleteIn, Body()]) -> dict[str, Any]:
        return get_runtime().complete_dust(dust_id, payload.text, payload.source)

    @app.post("/v1/dust/{dust_id}/permit")
    def dust_permit(dust_id: str) -> dict[str, Any]:
        return get_runtime().permit_dust(dust_id)

    @app.post("/v1/dust/{dust_id}/promote")
    def dust_promote(dust_id: str, payload: Annotated[DustPromoteIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or DustPromoteIn()
        return get_runtime().request_dust_promote(dust_id, body.origin or "spinning")

    @app.post("/v1/dust/{dust_id}/promote/confirm")
    def dust_promote_confirm(dust_id: str) -> dict[str, Any]:
        return get_runtime().confirm_dust_promote(dust_id)

    @app.post("/v1/dust/{dust_id}/promote/cancel")
    def dust_promote_cancel(dust_id: str) -> dict[str, Any]:
        return get_runtime().cancel_dust_promote(dust_id)

    @app.post("/v1/dust/{dust_id}/backtest")
    def dust_backtest(
        dust_id: str,
        payload: Annotated[BacktestIn | None, Body()] = None,
    ) -> dict[str, Any]:
        body = payload or BacktestIn()
        return get_runtime().backtest_dust(
            dust_id,
            window=body.window,
            start=body.start,
            end=body.end,
            style=body.style,
            stop_loss_pct=body.stop_loss_pct,
            take_profit_pct=body.take_profit_pct,
        )

    @app.get("/v1/dust/{dust_id}/chart")
    def dust_chart(dust_id: str, symbol: str | None = None) -> dict[str, Any]:
        result = get_runtime().dust_chart(dust_id, symbol=symbol)
        if not result.get("ok"):
            reason = str(result.get("reason") or "chart_failed")
            status = 404 if reason in {"unknown_dust", "no_backtest", "unknown_symbol"} else 400
            raise HTTPException(status_code=status, detail=reason)
        return result

    @app.post("/v1/asteroids")
    def compose_asteroid(payload: Annotated[AsteroidCompose, Body()]) -> dict[str, Any]:
        result = get_runtime().compose_asteroid(
            payload.sleeve_id,
            payload.factor_ids,
            name=payload.name,
            style=payload.style,
            stop_loss_pct=payload.stop_loss_pct,
            take_profit_pct=payload.take_profit_pct,
            hypothesis=payload.hypothesis,
        )
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "compose_failed")
        return result

    @app.patch("/v1/asteroids/{asteroid_id}")
    def patch_asteroid(asteroid_id: str, payload: Annotated[AsteroidPatch, Body()]) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "name": payload.name,
            "hypothesis": payload.hypothesis,
            "style": payload.style,
            "stop_loss_pct": payload.stop_loss_pct,
            "take_profit_pct": payload.take_profit_pct,
        }
        if payload.pinned is not None:
            fields["pinned"] = payload.pinned
        if payload.factor_ids is not None:
            fields["factor_ids"] = payload.factor_ids
        result = get_runtime().patch_asteroid(asteroid_id, fields)
        if not result.get("ok"):
            status = 400 if result.get("reason") in {"seed_legs_locked", "need_two_factors", "empty_patch"} else 404
            raise HTTPException(status_code=status, detail=result.get("reason") or "unknown_asteroid")
        return result

    @app.get("/v1/grokbot/jobs")
    def grokbot_jobs(asteroid_id: str | None = None) -> dict[str, Any]:
        return {"jobs": get_runtime().grokbot_public_jobs(asteroid_id)}

    @app.post("/v1/grokbot")
    def grokbot(payload: Annotated[GrokbotIn, Body()]) -> dict[str, Any]:
        result = get_runtime().dispatch_grokbot_planet(payload.asteroid_id, payload.kind)
        if not result.get("ok"):
            if result.get("reason") == "folded":
                status = 410
            elif result.get("reason") == "unknown_asteroid":
                status = 404
            else:
                status = 400
            raise HTTPException(status_code=status, detail=result.get("note") or result.get("reason") or "grokbot_failed")
        return result

    @app.post("/v1/research")
    def research(payload: Annotated[ResearchIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or ResearchIn()
        sleeve_ids = (body.sleeve_id,) if body.sleeve_id else None
        return {
            "results": get_runtime().research(asteroid_id=body.asteroid_id, sleeve_ids=sleeve_ids)
        }

    @app.get("/v1/quote-stream")
    def quote_stream() -> dict[str, Any]:
        return get_runtime().quote_stream_status()

    @app.post("/v1/quote-stream/start")
    def quote_stream_start() -> dict[str, Any]:
        return get_runtime().start_quote_stream()

    @app.post("/v1/quote-stream/stop")
    def quote_stream_stop() -> dict[str, Any]:
        return get_runtime().stop_quote_stream()

    @app.get("/v1/sessions")
    def sessions(q: str | None = None) -> dict[str, Any]:
        return get_runtime().list_sessions(q)

    @app.post("/v1/sessions")
    def create_session(payload: Annotated[SessionIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or SessionIn()
        return get_runtime().create_session(title=body.title, model=body.model)

    @app.get("/v1/sessions/{session_id}")
    def get_session(session_id: str) -> dict[str, Any]:
        payload = get_runtime().get_session(session_id)
        if not payload.get("ok"):
            raise HTTPException(status_code=404, detail=payload.get("reason") or "unknown_session")
        return payload

    @app.get("/v1/sessions/{session_id}/goal")
    def get_session_goal(session_id: str) -> dict[str, Any]:
        rt = get_runtime()
        if rt.db.get_chat_session(session_id) is None:
            raise HTTPException(status_code=404, detail="unknown_session")
        snap = rt.goal_public(session_id)
        return {"ok": True, "session_goal": snap, "goal": snap, "live": False}

    @app.post("/v1/sessions/{session_id}/goal/{action}")
    def session_goal_action(
        session_id: str,
        action: str,
        payload: Annotated[GoalActionIn | None, Body()] = None,
    ) -> dict[str, Any]:
        body = payload or GoalActionIn()
        if body.live:
            raise HTTPException(status_code=400, detail="live_forbidden")
        rt = get_runtime()
        if rt.db.get_chat_session(session_id) is None:
            raise HTTPException(status_code=404, detail="unknown_session")
        result = rt.apply_goal_action(
            action,
            session_id,
            live=False,
            replay_from=body.replay_from,
            start_ts=body.start_ts,
        )
        if not result.get("ok"):
            reason = str(result.get("reason") or "goal_action_failed")
            status = 404 if reason in {"no_session", "no_goal", "unknown_session"} else 400
            raise HTTPException(status_code=status, detail=reason)
        return result

    @app.patch("/v1/sessions/{session_id}")
    def patch_session(session_id: str, payload: Annotated[SessionIn, Body()]) -> dict[str, Any]:
        result = get_runtime().patch_session(session_id, payload.model_dump())
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_session")
        return result

    @app.delete("/v1/sessions/{session_id}")
    def delete_session(session_id: str) -> dict[str, Any]:
        result = get_runtime().delete_session(session_id)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_session")
        return result

    @app.get("/v1/memories")
    def memories() -> dict[str, Any]:
        return get_runtime().recall()

    @app.post("/v1/memories")
    def add_memory(payload: Annotated[MemoryIn, Body()]) -> dict[str, Any]:
        result = get_runtime().remember(payload.title or "", payload.body)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "empty_memory")
        return result

    @app.delete("/v1/memories/{memory_id}")
    def delete_memory(memory_id: int) -> dict[str, Any]:
        result = get_runtime().forget(memory_id)
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_memory")
        return result

    @app.get("/v1/coaching")
    def coaching(kind: str | None = None, status: str | None = None) -> dict[str, Any]:
        rt = get_runtime()
        rows = rt.db.list_coaching(status=status, kind=kind, limit=80)
        return {"coaching": [coaching_public(row) for row in rows]}

    @app.post("/v1/coaching")
    def add_coaching(payload: Annotated[CoachingIn, Body()]) -> dict[str, Any]:
        rt = get_runtime()
        result = rt.propose_coaching(payload.kind, payload.body)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "empty_coaching")
        if payload.status == "pinned":
            cid = (result.get("coaching") or {}).get("id")
            pinned = rt.pin_coaching(cid)
            if pinned.get("ok"):
                return pinned
        return result

    @app.patch("/v1/coaching/{coaching_id}")
    def patch_coaching(coaching_id: int, payload: Annotated[CoachingPatch, Body()]) -> dict[str, Any]:
        rt = get_runtime()
        status = (payload.status or "").strip()
        if status == "pinned":
            result = rt.pin_coaching(coaching_id)
        elif status == "retired":
            result = rt.retire_coaching(coaching_id)
        else:
            raise HTTPException(status_code=400, detail="bad_status")
        if not result.get("ok"):
            raise HTTPException(status_code=404, detail=result.get("reason") or "unknown_coaching")
        return result

    @app.get("/v1/capabilities")
    def capabilities() -> dict[str, Any]:
        return get_runtime().capability_status()

    @app.post("/v1/capabilities")
    def propose_capabilities(payload: Annotated[CapabilityIn, Body()]) -> dict[str, Any]:
        result = get_runtime().propose_capabilities(payload.scopes)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "empty_scopes")
        return result

    @app.post("/v1/capabilities/grant")
    def grant_capabilities(payload: Annotated[CapabilityIn | None, Body()] = None) -> dict[str, Any]:
        body = payload or CapabilityIn()
        result = get_runtime().grant_capabilities(body.grant_id, body.scopes)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "unknown_grant")
        return result

    @app.get("/v1/tape")
    def tape() -> dict[str, Any]:
        return get_runtime().tape_board()

    @app.get("/v1/tape/suggest")
    def tape_suggest(q: str = "", limit: int = 8, remote: bool = True) -> dict[str, Any]:
        """关注代码只读联想。禁价量字段；空 q 不拉联网。"""

        return get_runtime().tape_suggest(q, limit=limit, include_remote=bool(remote))

    @app.get("/v1/universe")
    def universe(as_of: str | None = None, sleeve_id: str = "us_equity") -> dict[str, Any]:
        """Read-only mining vs selection universes at an exact as_of. No RAG."""

        try:
            return get_runtime().universe_display(sleeve_id, as_of)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/datawarehouse")
    def datawarehouse(
        as_of: str | None = None,
        limit: int = 8,
        live_pull: bool = False,
    ) -> dict[str, Any]:
        """只读运维页。不能从这里拉全量或开主网。"""

        return get_runtime().datawarehouse_page(as_of=as_of, limit=limit, live_pull=live_pull)

    @app.get("/v1/sputnik/intel")
    def sputnik_intel(
        sleeve_id: str | None = None,
        symbol: str | None = None,
        kind: str | None = None,
        limit: int = 40,
    ) -> dict[str, Any]:
        """L4 投研情报只读汇总。严禁进晋升。"""

        result = get_runtime().list_sputnik_intel(
            sleeve_id=sleeve_id,
            symbol=symbol,
            kind=kind,
            limit=limit,
        )
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "bad_intel_query")
        return result

    @app.post("/v1/sputnik/intel")
    def add_sputnik_intel(payload: Annotated[SputnikIntelIn, Body()]) -> dict[str, Any]:
        """L4 投研情报留痕。仅写笔记，不触发研究或晋升。"""

        result = get_runtime().add_sputnik_intel(
            sleeve_id=payload.sleeve_id,
            symbol=payload.symbol,
            kind=payload.kind,
            title=payload.title,
            body=payload.body,
            source=payload.source,
            published_at=payload.published_at,
        )
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "bad_intel")
        return result

    @app.get("/v1/sentiment")
    def sentiment() -> dict[str, Any]:
        return get_runtime().sentiment_board()

    @app.post("/v1/tape/watch")
    def add_watch(payload: Annotated[WatchIn, Body()]) -> dict[str, Any]:
        result = get_runtime().add_watch(payload.sleeve_id, payload.symbol)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "watch_failed")
        return result

    @app.put("/v1/tape/watch/order")
    def reorder_watch(payload: Annotated[WatchOrderIn, Body()]) -> dict[str, Any]:
        result = get_runtime().reorder_watch(
            payload.sleeve_id,
            payload.symbols,
            allow_seed=bool(payload.allow_seed),
        )
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("reason") or "watch_order_failed")
        return result

    @app.delete("/v1/tape/watch/{sleeve_id}/{symbol}")
    def remove_watch(sleeve_id: str, symbol: str, allow_seed: bool = False) -> dict[str, Any]:
        result = get_runtime().remove_watch(sleeve_id, symbol, allow_seed=bool(allow_seed))
        if not result.get("ok"):
            status = 400 if result.get("reason") == "seed_watch_locked" else 404
            raise HTTPException(status_code=status, detail=result.get("reason") or "unknown_watch")
        return result

    @app.post("/v1/asteroids/{asteroid_id}/backtest")
    def backtest_asteroid(
        asteroid_id: str,
        payload: Annotated[BacktestIn | None, Body()] = None,
    ) -> dict[str, Any]:
        body = payload or BacktestIn()
        result = get_runtime().backtest_asteroid(
            asteroid_id,
            window=body.window,
            start=body.start,
            end=body.end,
            style=body.style,
            stop_loss_pct=body.stop_loss_pct,
            take_profit_pct=body.take_profit_pct,
        )
        if not result.get("ok"):
            status = 404 if result.get("reason") == "unknown_asteroid" else 400
            raise HTTPException(status_code=status, detail=result.get("reason") or "backtest_failed")
        return result

    @app.get("/v1/asteroids/{asteroid_id}/chart")
    def asteroid_chart(
        asteroid_id: str,
        symbol: str | None = None,
        mode: str = "backtest",
    ) -> dict[str, Any]:
        result = get_runtime().asteroid_chart(asteroid_id, symbol=symbol, mode=mode)
        if not result.get("ok"):
            reason = str(result.get("reason") or "chart_failed")
            status = 404 if reason in {"unknown_asteroid", "no_backtest", "unknown_symbol"} else 400
            raise HTTPException(status_code=status, detail=reason)
        return result

    @app.post("/v1/chat")
    def chat(payload: Annotated[ChatIn, Body()], request: Request) -> Any:
        rt = get_runtime()
        accept = (request.headers.get("accept") or "").lower()
        if "text/event-stream" not in accept:
            return rt.handle_chat(
                payload.message,
                asteroid_id=payload.asteroid_id,
                session_id=payload.session_id,
                model=payload.model,
            )

        def events():
            yield ":\n\n"
            try:
                for event in rt.handle_chat_events(
                    payload.message,
                    asteroid_id=payload.asteroid_id,
                    session_id=payload.session_id,
                    model=payload.model,
                ):
                    yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
            except Exception as exc:  # noqa: BLE001
                yield f"data: {json.dumps({'type': 'error', 'text': str(exc)}, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/v1/factors")
    def factors() -> dict[str, Any]:
        return {"board": get_runtime().overview()["board"]}

    @app.get("/v1/factors/{factor_id}/why")
    def why(factor_id: str, sleeve_id: str | None = None) -> dict[str, Any]:
        return {"items": get_runtime().why(factor_id, sleeve_id)}

    @app.post("/v1/kill")
    def kill(payload: Annotated[KillIn, Body()]) -> dict[str, Any]:
        return get_runtime().trip(payload.reason)

    @app.post("/v1/kill/reset")
    def kill_reset() -> dict[str, Any]:
        return get_runtime().reset_kill()

    @app.post("/v1/paper/order")
    def paper_order(payload: Annotated[OrderIn, Body()]) -> dict[str, Any]:
        rt = get_runtime()
        return rt.operator.place(
            payload.market_id,
            Order(symbol=payload.symbol, side=payload.side, quantity=payload.quantity, factor_id=payload.factor_id),  # type: ignore[arg-type]
            live_enabled=False,
        )

    @app.post("/v1/sandbox/advance")
    def sandbox_advance(payload: Annotated[SandboxIn | None, Body()] = None) -> dict[str, Any]:
        rt = get_runtime()
        body = payload or SandboxIn()
        sleeve_id = str(body.sleeve_id or "")
        sleeves = (sleeve_id,) if sleeve_id in SLEEVE_BY_ID else None
        return rt.advance_second_sandbox(asteroid_id=body.asteroid_id, sleeve_ids=sleeves)

    @app.get("/v1/safety")
    def safety() -> dict[str, Any]:
        rt = get_runtime()
        return {
            "live_enabled": rt.settings.live_enabled(),
            "live_requires": ["PULSAR_LIVE=true", f"PULSAR_LIVE_CONFIRM={LIVE_CONFIRM_PHRASE}"],
            "grokbot_scope": rt.settings.pulsar_grokbot_scope,
            "ibkr_live": False,
            "default_mode": "paper/sim",
        }

    @app.get("/mcp/manifest")
    def manifest() -> dict[str, Any]:
        return mcp_manifest()

    @app.post("/mcp/call")
    def call(payload: Annotated[McpIn, Body()], x_pulsar_token: str | None = Header(default=None)) -> dict[str, Any]:
        rt = get_runtime()
        expected = rt.settings.pulsar_mcp_token
        if expected and x_pulsar_token != expected:
            raise HTTPException(status_code=401, detail="bad mcp token")
        try:
            return mcp_call(rt, payload.tool, payload.arguments, token_scope=rt.settings.pulsar_grokbot_scope)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    planets = STATIC_DIR / "planets"
    planets.mkdir(exist_ok=True)
    app.mount("/planets", StaticFiles(directory=planets), name="planets")
    marks = STATIC_DIR / "marks"
    marks.mkdir(exist_ok=True)
    app.mount("/marks", StaticFiles(directory=marks), name="marks")
    vendor = STATIC_DIR / "vendor"
    vendor.mkdir(exist_ok=True)
    app.mount("/vendor", StaticFiles(directory=vendor), name="vendor")
    return app


app = create_app()
