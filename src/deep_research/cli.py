"""Command line interface."""

import json
from datetime import datetime
from typing import Annotated

import typer

from . import evals
from .config import load_config, reports_dir
from .db import ACTIVE
from .pipeline.plan import plan_path, trim
from .pipeline.schemas import Plan
from .worker import Worker, acquire_lock, open_db

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Slow, resumable deep research on local models.",
)


def fail(message: str) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(1)


def get_job(job_id: int) -> dict:
    return open_db().job(job_id) or fail(f"no job {job_id}")


def queue(
    question: str, profile: str, budget: str, now: bool, approve: bool, academic: bool
) -> int:
    cfg = load_config()
    if profile not in cfg["profiles"]:
        fail(f"unknown profile; choose from {', '.join(cfg['profiles'])}")
    if budget not in cfg["budgets"]:
        fail(f"unknown budget; choose from {', '.join(cfg['budgets'])}")
    if not question.strip():
        fail("the question is empty")
    options = {
        "budget": cfg["budgets"][budget],
        "budget_name": budget,
        "run_now": now,
        "approve": approve,
        "academic": academic,
    }
    return open_db().create_job(question.strip(), profile, options)


@app.command()
def new(
    question: str,
    profile: Annotated[str, typer.Option("--profile", "-p")] = "day",
    budget: Annotated[str, typer.Option("--budget", "-b")] = "standard",
    now: Annotated[bool, typer.Option(help="Ignore the overnight window.")] = False,
    approve: Annotated[bool, typer.Option(help="Pause so you can edit the plan.")] = False,
    academic: Annotated[bool | None, typer.Option(help="Search arXiv and OpenAlex.")] = None,
):
    """Queue a research job."""
    if academic is None:
        academic = load_config()["search"]["academic"]
    job_id = queue(question, profile, budget, now, approve, academic)
    typer.echo(f"queued job {job_id}")
    lock = acquire_lock()
    if lock:
        lock.close()
        typer.echo("no worker is running: start `research worker` or the systemd service")


@app.command("list")
def list_jobs():
    """List jobs."""
    for job in open_db().jobs():
        created = datetime.fromtimestamp(job["created"]).strftime("%m-%d %H:%M")
        typer.echo(
            f"{job['id']:>4}  {job['status']:<17} {job['profile']:<9} {created}  "
            f"{job['question'][:60]}"
        )


@app.command()
def status(job_id: int):
    """Progress and recent events for a job."""
    db = open_db()
    job = get_job(job_id)
    typer.echo(f"job {job_id}: {job['status']} ({job['profile']}, {job['options']['budget_name']})")
    typer.echo(f"question: {job['question']}")
    typer.echo(f"stage: {job['stage'] or '-'}")
    typer.echo(f"model and network time: {db.active_seconds(job_id) / 60:.0f} min")
    if job["error"]:
        typer.echo(f"last error: {job['error']}")
    if job["report_path"]:
        typer.echo(f"report: {job['report_path']}")
    for event in db.events(job_id):
        typer.echo(f"  {datetime.fromtimestamp(event['ts']):%m-%d %H:%M:%S}  {event['message']}")


@app.command()
def show(job_id: int):
    """Print a finished report."""
    get_job(job_id)
    path = reports_dir() / f"job-{job_id:04d}.md"
    if not path.exists():
        fail("no report yet")
    typer.echo(path.read_text())


@app.command()
def plan(job_id: int):
    """Print the plan and where to edit it."""
    get_job(job_id)
    path = plan_path(job_id)
    if not path.exists():
        fail("no plan yet")
    typer.echo(f"# {path}\n{path.read_text()}")


@app.command()
def approve(job_id: int):
    """Accept the (possibly edited) plan and continue."""
    db = open_db()
    job = get_job(job_id)
    if job["status"] != "awaiting_approval":
        fail(f"job is {job['status']}, not awaiting approval")
    try:
        edited = Plan.model_validate(json.loads(plan_path(job_id).read_text()))
    except ValueError as exc:
        fail(f"plan file is invalid: {exc}")
    db.put_step(job_id, "plan", trim(edited, job["options"]["budget"]).model_dump())
    job["options"]["approved"] = True
    db.transition(job_id, ("awaiting_approval",), "queued", options=job["options"])
    typer.echo("approved")


def change(job_id: int, allowed: tuple[str, ...], status: str, **fields) -> None:
    job = get_job(job_id)
    if not open_db().transition(job_id, allowed, status, **fields):
        fail(f"cannot do that: job is {job['status']}")
    typer.echo(f"job {job_id}: {status}")


@app.command()
def pause(job_id: int):
    """Pause after the current step."""
    change(job_id, ("queued", "running"), "paused")


@app.command()
def resume(
    job_id: int,
    now: Annotated[bool, typer.Option(help="Ignore the overnight window.")] = False,
):
    """Re-queue a paused, failed, cancelled or waiting job. Saved steps are kept."""
    job = get_job(job_id)
    if now:
        job["options"]["run_now"] = True
    change(
        job_id,
        ("paused", "failed", "cancelled", "queued"),
        "queued",
        error="",
        attempts=0,
        not_before=0,
        options=job["options"],
    )


@app.command()
def cancel(job_id: int):
    """Cancel a job."""
    change(job_id, ACTIVE, "cancelled")


@app.command()
def worker(once: Annotated[bool, typer.Option(help="Exit when nothing is runnable.")] = False):
    """Run queued jobs."""
    try:
        Worker().run(once=once)
    except RuntimeError as exc:
        fail(str(exc))
    except KeyboardInterrupt:
        pass


@app.command()
def doctor(hashes: Annotated[bool, typer.Option(help="Verify model checksums.")] = False):
    """Check that everything needed is in place."""
    from .doctor import checks

    bad = False
    for state, name, detail in checks(hashes):
        bad |= state == "fail"
        typer.echo(f"[{state:^4}] {name}: {detail}")
    raise typer.Exit(int(bad))


@app.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def bench(ctx: typer.Context, profile: str = "day"):
    """Measure tokens/s. Extra llama-server flags go after `--`."""
    from .bench import bench as run

    lock = acquire_lock()
    if lock is None:
        fail("stop the worker first (systemctl --user stop research-worker)")
    try:
        typer.echo(json.dumps(run(profile, ctx.args), indent=2))
    except RuntimeError as exc:
        fail(str(exc))
    finally:
        lock.close()


@app.command("eval-queue")
def eval_queue(
    profile: Annotated[str, typer.Option("--profile", "-p")] = "day",
    budget: Annotated[str, typer.Option("--budget", "-b")] = "quick",
):
    """Queue the evaluation questions."""
    for question in evals.questions():
        job_id = queue(question["text"], profile, budget, False, False, True)
        typer.echo(f"queued job {job_id} ({question['id']})")


@app.command("eval-judge")
def eval_judge(profile: Annotated[str, typer.Option("--profile", "-p")] = "day"):
    """Test how well a profile's model checks claims."""
    lock = acquire_lock()
    if lock is None:
        fail("stop the worker first (systemctl --user stop research-worker)")
    try:
        typer.echo(json.dumps(evals.judge(profile), indent=2))
    except RuntimeError as exc:
        fail(str(exc))
    finally:
        lock.close()


@app.command("eval-score")
def eval_score():
    """Score finished evaluation jobs."""
    rows = evals.score(open_db())
    if not rows:
        typer.echo("no finished evaluation jobs")
    for row in rows:
        typer.echo("  ".join(f"{k}={v}" for k, v in row.items()))


if __name__ == "__main__":
    app()
