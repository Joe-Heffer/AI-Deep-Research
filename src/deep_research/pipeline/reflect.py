from .context import Context
from .schemas import Plan, Reflection


def reflect(
    ctx: Context, plan: Plan, evidence: list[dict], used: list[str], round_no: int
) -> Reflection:
    def run():
        blocks = []
        for i, sub in enumerate(plan.subquestions, 1):
            points = [e["point"][:200] for e in evidence if e["sub"] == i - 1][:12]
            blocks.append(
                f"{i}. {sub.question}\n"
                + ("\n".join(f"   - {p}" for p in points) or "   (nothing found)")
            )
        return ctx.ask(
            "reflect",
            Reflection,
            question=ctx.question,
            evidence="\n".join(blocks),
            used="\n".join(f"- {q}" for q in used[-30:]),
            queries=ctx.budget["queries"],
        ).model_dump()

    return Reflection.model_validate(ctx.step(f"reflect:{round_no}", run))
