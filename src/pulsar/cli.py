from __future__ import annotations

import json
from pathlib import Path

import typer
import uvicorn

from pulsar.config import get_settings
from pulsar.dev.reflux import (
    assert_reviewed_for_commit,
    high_weight_failures,
    list_diary_notes,
    mark_reviewed,
    write_handoff_draft,
)
from pulsar.runtime import build_runtime

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Pulsar paper-first wealth agent")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the API used by the web UI."""
    uvicorn.run("pulsar.api.app:app", host=host, port=port, reload=False)


@app.command()
def research(asteroid: str | None = None) -> None:
    """Run one published-catalog research + gauntlet + paper fills. Optional --asteroid pins a 小行星."""
    rt = build_runtime()
    result = rt.research(asteroid_id=asteroid)
    typer.echo(json.dumps(result, indent=2, default=str))


@app.command()
def overview() -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.overview(), indent=2, default=str))


@app.command()
def seed() -> None:
    """Create the sqlite file and run a demo research cycle."""
    settings = get_settings()
    settings.ensure_dirs()
    rt = build_runtime(settings)
    rt.research()
    typer.echo(f"Seeded {settings.pulsar_db_path}")
    typer.echo(json.dumps({"board": rt.overview()["board"]}, indent=2, default=str))


@app.command()
def mcp_manifest() -> None:
    from pulsar.mcp_server import mcp_manifest as manifest

    typer.echo(json.dumps(manifest(), indent=2))


@app.command()
def improve(mode: str = "thrifty", sleeve: str = "crypto_spot") -> None:
    """One Recursive Self-Improvement step. Writes harness snapshots, never fills."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.improve(mode=mode, sleeve_id=sleeve), indent=2, default=str))


harness_app = typer.Typer(help="Research-harness snapshots (not order rollback)")
app.add_typer(harness_app, name="harness")


@harness_app.command("list")
def harness_list(sleeve: str = "crypto_spot") -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.harness_status(sleeve), indent=2, default=str))


@harness_app.command("rollback")
def harness_rollback(sleeve: str, version: int) -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.rollback_harness(sleeve, version), indent=2, default=str))


asteroid_app = typer.Typer(help="Named strategy packs (小行星)")
app.add_typer(asteroid_app, name="asteroid")


@asteroid_app.command("list")
def asteroid_list() -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.list_asteroids(), indent=2, default=str))


@asteroid_app.command("show")
def asteroid_show(asteroid_id: str) -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.get_asteroid(asteroid_id), indent=2, default=str))


@asteroid_app.command("rename")
def asteroid_rename(asteroid_id: str, name: str) -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.patch_asteroid(asteroid_id, {"name": name}), indent=2, default=str))


@asteroid_app.command("hypothesis")
def asteroid_hypothesis(asteroid_id: str, text: str) -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.patch_asteroid(asteroid_id, {"hypothesis": text}), indent=2, default=str))


@app.command()
def replay(run_id: str | None = None) -> None:
    """Show a research-run replay (gates + curves). Does not re-place fills."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.replay(run_id), indent=2, default=str))


grokbot_app = typer.Typer(help="Legacy paper queue. Planet research is folded; use Recursive Self-Improvement.")
app.add_typer(grokbot_app, name="grokbot")


@grokbot_app.command("jobs")
def grokbot_jobs() -> None:
    rt = build_runtime()
    typer.echo(json.dumps(rt.grokbot_jobs(), indent=2, default=str))


@grokbot_app.command("queue")
def grokbot_queue(kind: str = "research", asteroid: str | None = None) -> None:
    """Enqueue research, improve, or validate. Does not run it and stores no secrets."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.queue_grokbot(kind, asteroid), indent=2, default=str))


@grokbot_app.command("work")
def grokbot_work() -> None:
    """Claim and run the oldest queued job on this computer."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.work_grokbot(), indent=2, default=str))


@grokbot_app.command("overnight")
def grokbot_overnight(mode: str = "thrifty") -> None:
    """Drain queued paper jobs until the wall-clock, round, or token budget stops."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.overnight_grokbot(mode), indent=2, default=str))


@app.command()
def venues() -> None:
    """Probe Binance testnet account + IBKR TWS. Research fills stay local."""
    rt = build_runtime()
    typer.echo(json.dumps(rt.venue_status(force=True), indent=2, default=str))


@app.command()
def live_status() -> None:
    settings = get_settings()
    typer.echo(
        json.dumps(
            {
                "live_enabled": settings.live_enabled(),
                "flag": settings.pulsar_live,
                "confirm_set": bool(settings.pulsar_live_confirm),
            }
        )
    )


@app.command(name="eval")
def eval_cmd(
    suite: str = "all",
    layer: str = typer.Option("kernel", "--layer", help="评测层级：kernel | behavior | all"),
    live_llm: bool = typer.Option(False, "--live-llm", help="行为评测启用真实对话模型实测"),
    json_output: bool = False,
) -> None:
    """Run offline Agent kernel/behavior benchmarks in isolated sandboxes."""
    rt = build_runtime()
    try:
        res = rt.run_agent_evals(suites=suite, layer=layer, live_llm=live_llm, persist=True)
        if json_output:
            typer.echo(json.dumps(res, indent=2, ensure_ascii=False, default=str))
        else:
            if not res.get("ok"):
                typer.echo(f"评测失败：{res.get('detail') or res.get('reason') or 'unknown_error'}")
            else:
                typer.echo(
                    f"{res['summary_zh']} | 编号 {res['eval_id']} | 用时 {res.get('duration_ms', 0)} ms | 主网关闭={not res.get('live_enabled')}"
                )
                typer.echo("-" * 72)
                for idx, item in enumerate(res.get("cases") or [], start=1):
                    badge = "通过" if item.get("passed") else "未过"
                    typer.echo(f"{idx}. [{badge}] {item.get('name_zh')} ({item.get('id')})")
                    typer.echo(f"   {item.get('detail_zh')}")
        if not res.get("ok") or not res.get("passed"):
            raise typer.Exit(code=1)
    finally:
        rt.db.close()


@app.command(hidden=True)
def reflux(
    mark_reviewed_path: Path | None = typer.Option(
        None,
        "--mark-reviewed",
        help="Stamp a draft as reviewed. Developer gate only.",
    ),
    check: Path | None = typer.Option(
        None,
        "--check",
        help="Exit with error unless a person reviewed this draft.",
    ),
) -> None:
    """Write a developer-side reflux draft from session notes and heavy failures.

    Hidden from default help. Pulse users never see these files.
    A person on the development side must review the draft before it can be committed.
    """
    if mark_reviewed_path is not None:
        path = mark_reviewed(mark_reviewed_path)
        typer.echo(json.dumps({"ok": True, "reviewed": True, "path": str(path)}))
        return
    if check is not None:
        assert_reviewed_for_commit(check)
        typer.echo(json.dumps({"ok": True, "reviewed": True, "path": str(check)}))
        return
    rt = build_runtime()
    notes = list_diary_notes(rt.settings.pulsar_data_dir)
    failures = high_weight_failures(rt.db)
    path = write_handoff_draft(rt.settings.pulsar_data_dir, notes=notes, failures=failures)
    typer.echo(
        json.dumps(
            {"ok": True, "draft": str(path), "reviewed": False, "notes": len(notes), "failures": len(failures)},
            default=str,
        )
    )


def main() -> None:
    Path("data").mkdir(exist_ok=True)
    app()


if __name__ == "__main__":
    main()
