import json
from pathlib import Path

from ..config import data_dir
from .context import Context
from .schemas import Plan


def plan_path(job_id: int) -> Path:
    return data_dir() / "jobs" / str(job_id) / "plan.json"


def trim(plan: Plan, budget: dict) -> Plan:
    plan.subquestions = plan.subquestions[: budget["subquestions"]]
    for sub in plan.subquestions:
        sub.queries = sub.queries[: budget["queries"]]
    return plan


def make_plan(ctx: Context) -> Plan:
    def generate():
        plan = ctx.ask(
            "plan",
            Plan,
            question=ctx.question,
            subquestions=ctx.budget["subquestions"],
            queries=ctx.budget["queries"],
        )
        return trim(plan, ctx.budget).model_dump()

    plan = Plan.model_validate(ctx.step("plan", generate))
    path = plan_path(ctx.job["id"])
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(plan.model_dump(), indent=2) + "\n")
    return plan
