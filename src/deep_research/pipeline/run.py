"""Drive a job through the stages. Re-running replays saved steps and carries on."""

import math

from ..report import render
from ..text import canonical_url, normalise
from .context import Context, Stopped
from .extract import extract
from .gather import fetch, search
from .plan import make_plan
from .reflect import reflect
from .schemas import Plan
from .write import write_sections, write_summary


class Research:
    def __init__(self, ctx: Context, plan: Plan):
        self.ctx = ctx
        self.plan = plan
        self.evidence: list[dict] = []
        self.seen_urls: set[str] = set()
        self.seen_quotes: set[str] = set()
        self.failed: list[dict] = []
        self.warnings: set[str] = set()
        self.used_queries: list[str] = []
        self.pages = 0
        self.rejected = 0
        self.stop_reason = ""

    def over_time(self, key: str) -> bool:
        # Saved as a step so that a resumed job makes the same decision again.
        limit = self.ctx.budget["max_hours"] * 3600
        return self.ctx.step(
            f"time:{key}", lambda: self.ctx.db.active_seconds(self.ctx.job["id"]) >= limit
        )

    def gather_round(self, round_no: int, queries: list[tuple[int, str]], cap: int) -> None:
        per_sub = math.ceil(cap / max(1, len({sub for sub, _ in queries})))
        taken: dict[int, int] = {}
        round_pages = 0
        for number, (sub, query) in enumerate(queries):
            if round_pages >= cap:
                return
            subquestion = self.plan.subquestions[sub].question
            self.ctx.stage(f"round {round_no + 1}: searching {number + 1}/{len(queries)}")
            self.used_queries.append(query)
            found = search(self.ctx, query)
            self.warnings.update(found["warnings"])
            got = 0
            for result in found["results"]:
                if (
                    got >= self.ctx.budget["pages_per_query"]
                    or round_pages >= cap
                    or taken.get(sub, 0) >= per_sub
                ):
                    break
                url = canonical_url(result["url"])
                if url in self.seen_urls:
                    continue
                self.seen_urls.add(url)
                if self.over_time(f"{round_no}:{url}"):
                    self.stop_reason = "time budget reached"
                    return
                page = fetch(self.ctx, result)
                if not page["ok"]:
                    self.failed.append(page)
                    continue
                self.ctx.stage(f"round {round_no + 1}: reading page {self.pages + 1}")
                reply = extract(self.ctx, page, subquestion, query)
                got += 1
                round_pages += 1
                self.pages += 1
                taken[sub] = taken.get(sub, 0) + 1
                self.rejected += reply["rejected"]
                self.add(sub, page, reply["quotes"])

    def add(self, sub: int, page: dict, quotes: list[dict]) -> None:
        for quote in quotes:
            key = normalise(quote["quote"]).lower()
            if key in self.seen_quotes:
                continue
            self.seen_quotes.add(key)
            self.evidence.append(
                {
                    "id": f"E{len(self.evidence) + 1}",
                    "sub": sub,
                    "url": page["url"],
                    "title": page["title"] or page["url"],
                    "kind": page["kind"],
                    **quote,
                }
            )

    def gather(self) -> None:
        budget = self.ctx.budget
        rounds = budget["rounds"]
        # Keep some of the page budget back for follow-up rounds.
        first = budget["max_pages"] if rounds == 1 else math.ceil(budget["max_pages"] * 0.7)
        queries = [
            (i, sub.queries[q])
            for q in range(max(len(s.queries) for s in self.plan.subquestions))
            for i, sub in enumerate(self.plan.subquestions)
            if q < len(sub.queries)
        ]
        for round_no in range(rounds):
            before = len(self.evidence)
            remaining = budget["max_pages"] - self.pages
            self.gather_round(round_no, queries, first if round_no == 0 else remaining)
            self.ctx.log(f"round {round_no + 1}: {self.pages} pages, {len(self.evidence)} quotes")
            if self.stop_reason:
                return
            if round_no + 1 >= rounds:
                self.stop_reason = "round limit reached"
            elif self.pages >= budget["max_pages"]:
                self.stop_reason = "page budget reached"
            elif round_no and len(self.evidence) == before:
                self.stop_reason = "no new evidence"
            if self.stop_reason:
                return
            self.ctx.stage(f"round {round_no + 1}: looking for gaps")
            gaps = reflect(self.ctx, self.plan, self.evidence, self.used_queries, round_no).gaps
            used = {q.lower() for q in self.used_queries}
            queries = [
                (g.subquestion - 1, q)
                for g in gaps
                if 0 < g.subquestion <= len(self.plan.subquestions)
                for q in g.queries[: budget["queries"]]
                if q.lower() not in used
            ]
            if not queries:
                self.stop_reason = "no gaps found"
                return


def run_job(ctx: Context) -> str | None:
    """Run to completion. Returns the report text, or None if waiting for plan approval."""
    ctx.stage("planning")
    plan = make_plan(ctx)
    current = ctx.db.job(ctx.job["id"])["options"]
    if current.get("approve") and not current.get("approved"):
        if not ctx.db.transition(ctx.job["id"], ("running",), "awaiting_approval"):
            raise Stopped("status changed")
        return None
    research = Research(ctx, plan)
    research.gather()
    if not research.evidence:
        raise RuntimeError(
            "no usable evidence was found; check `research doctor` and the job's events"
        )
    sections = write_sections(ctx, plan, research.evidence)
    summary = write_summary(ctx, sections, research.evidence)
    ctx.stage("assembling report")
    ctx.check()
    return render(ctx.job, plan, summary, sections, research)
