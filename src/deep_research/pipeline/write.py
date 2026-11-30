from ..text import rank
from .context import Context
from .schemas import Plan, Section, Summary
from .verify import verify


def listing(items: list[dict]) -> str:
    return "\n".join(
        f'[{e["id"]}] "{e["quote"]}" (from: {e["title"]}; shows: {e["point"][:200]})' for e in items
    )


def write_sections(ctx: Context, plan: Plan, evidence: list[dict]) -> list[dict]:
    by_id = {e["id"]: e for e in evidence}
    sections = []
    for i, sub in enumerate(plan.subquestions):
        found = [e for e in evidence if e["sub"] == i]
        if not found:
            continue
        order = rank(
            sub.question,
            [f"{e['quote']} {e['point']}" for e in found],
            ctx.budget["evidence_per_section"],
        )
        chosen = [found[j] for j in sorted(order)]
        ctx.stage(f"writing section {i + 1}/{len(plan.subquestions)}")

        def run(sub=sub, chosen=chosen):
            return ctx.ask(
                "section",
                Section,
                max_tokens=3000,
                question=ctx.question,
                subquestion=sub.question,
                evidence=listing(chosen),
            ).model_dump()

        section = Section.model_validate(ctx.step(f"section:{i}", run))
        allowed = {e["id"]: by_id[e["id"]] for e in chosen}
        ctx.stage(f"checking section {i + 1}/{len(plan.subquestions)}")
        sentences = [s for p in section.paragraphs for s in p.sentences]
        checked = iter(
            verify(ctx, [s for s in sentences if s.text.strip()], allowed, f"verify:{i}")
        )
        paragraphs = [
            [next(checked) for s in p.sentences if s.text.strip()] for p in section.paragraphs
        ]
        sections.append(
            {"heading": section.heading, "question": sub.question, "paragraphs": paragraphs}
        )
    return sections


def write_summary(ctx: Context, sections: list[dict], evidence: list[dict]) -> list[dict]:
    good = [c for s in sections for p in s["paragraphs"] for c in p if c["verdict"] == "supported"][
        :40
    ]
    if not good:
        return []
    ids = {i for c in good for i in c["evidence"]}
    allowed = {e["id"]: e for e in evidence if e["id"] in ids}
    ctx.stage("summarising")

    def run():
        findings = "\n".join(f"- {c['text']} [{', '.join(c['evidence'])}]" for c in good)
        return ctx.ask("summary", Summary, question=ctx.question, findings=findings).model_dump()

    summary = Summary.model_validate(ctx.step("summary", run))
    return verify(ctx, summary.sentences, allowed, "verify:summary")
