"""Command-line access to CrosscheckAI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Annotated

import typer

from claimscope import runtime

app = typer.Typer(no_args_is_help=True, help="Compare document claims with evidence.")


def default_work() -> Path:
    return Path(os.environ.get("CLAIMSCOPE_HOME", ".claimscope/runs")) / uuid.uuid4().hex[:12]


def emit(data: dict, output: Path | None = None) -> None:
    content = json.dumps(data, indent=2, ensure_ascii=False, default=str)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content + "\n", encoding="utf-8")
    else:
        typer.echo(content)


def invoke(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except (ValueError, OSError, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def analyze(
    files: Annotated[list[Path], typer.Argument(exists=True, dir_okay=False, readable=True)],
    work: Annotated[
        Path | None, typer.Option("--work", help="Run directory. Reuse it to resume.")
    ] = None,
    mode: Annotated[str, typer.Option(help="auto, single, sequential, or parallel")] = "auto",
    provider: Annotated[str, typer.Option(help="codex or mock")] = "codex",
    max_workers: Annotated[int, typer.Option(min=1, help="Maximum concurrent workers.")] = 4,
    max_attempts: Annotated[int, typer.Option(min=1, help="Maximum attempts per task.")] = 2,
    token_budget: Annotated[int, typer.Option(min=1, help="Total token budget.")] = 2_000_000,
    task_timeout: Annotated[int, typer.Option(min=1, help="Task timeout in seconds.")] = 120,
    max_tasks: Annotated[int, typer.Option(min=1, help="Maximum planned tasks.")] = 128,
    max_calls: Annotated[int, typer.Option(min=1, help="Maximum task attempts in the run.")] = 256,
):
    """Analyze documents, or resume an interrupted run in the same directory."""
    if mode not in {"auto", "single", "sequential", "parallel"} or provider not in {
        "codex",
        "mock",
    }:
        raise typer.BadParameter("Invalid mode or provider")
    work = work or default_work()
    typer.echo(f"Run directory: {work}", err=True)
    result = invoke(
        runtime.run,
        [str(p.resolve()) for p in files],
        str(work),
        mode=mode,
        provider=provider,
        max_workers=max_workers,
        max_attempts=max_attempts,
        token_budget=token_budget,
        task_timeout=task_timeout,
        max_tasks=max_tasks,
        max_calls=max_calls,
    )
    emit(result)
    if (
        result.get("state") not in {"review", "complete"}
        or result.get("coverage", {}).get("complete") is False
    ):
        raise typer.Exit(1)


@app.command()
def status(work: Annotated[Path, typer.Argument(exists=True, file_okay=False)]):
    """Show saved progress and findings."""
    emit(invoke(runtime.status, str(work)))


@app.command()
def decide(
    work: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    finding_id: str,
    decision: Annotated[str, typer.Argument(help="approved, rejected, or review")],
):
    """Record a human review decision."""
    if decision not in {"approved", "rejected", "review"}:
        raise typer.BadParameter("Decision must be approved, rejected, or review")
    result = invoke(runtime.decide, str(work), finding_id, decision)
    emit(result if isinstance(result, dict) else invoke(runtime.status, str(work)))


@app.command()
def report(
    work: Annotated[Path, typer.Argument(exists=True, file_okay=False)],
    output: Annotated[
        Path | None, typer.Option("--output", help="Write the approved report as JSON.")
    ] = None,
):
    """Export the report after all findings have been reviewed."""
    result = invoke(runtime.report, str(work))
    emit(result, output)
    if output:
        typer.echo(f"Report written to {output}", err=True)


@app.command()
def ui():
    """Launch the Streamlit workspace."""
    subprocess.run(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(Path(__file__).with_name("ui.py")),
            "--server.address",
            "127.0.0.1",
            "--theme.base",
            "light",
            "--theme.primaryColor",
            "#FF4F1F",
            "--theme.backgroundColor",
            "#FFFFFF",
            "--theme.secondaryBackgroundColor",
            "#F2F2EF",
            "--theme.textColor",
            "#121212",
        ],
        check=True,
    )
