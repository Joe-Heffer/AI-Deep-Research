"""Claim-level checking: rules in code first, then the model as judge."""

from ..text import figures, numbers, strip_marks
from .context import Context
from .schemas import Rewrites, Sentence, Verdicts

BATCH = 5


def support_text(ids: list[str], evidence: dict[str, dict]) -> str:
    return " ".join(f"{evidence[i]['quote']} {evidence[i]['title']}" for i in ids)


def missing_numbers(text: str, ids: list[str], evidence: dict[str, dict]) -> set[str]:
    return figures(text) - numbers(support_text(ids, evidence))


def render_claims(claims: list[dict], evidence: dict[str, dict]) -> str:
    blocks = []
    for n, claim in enumerate(claims, 1):
        quotes = "\n".join(
            f'  - "{evidence[i]["quote"]}" (from: {evidence[i]["title"]})'
            for i in claim["evidence"]
        )
        blocks.append(f"Claim {n}: {claim['text']}\nQuotes:\n{quotes}")
    return "\n\n".join(blocks)


def judge(ctx: Context, claims: list[dict], evidence: dict[str, dict], key: str) -> list[str]:
    """One verdict per claim: supported, partial, unsupported or unchecked."""
    verdicts: list[str] = []
    for start in range(0, len(claims), BATCH):
        batch = claims[start : start + BATCH]

        def run(batch=batch):
            reply = ctx.ask("verify", Verdicts, claims=render_claims(batch, evidence))
            by_number = {v.claim: v.verdict for v in reply.verdicts}
            return [by_number.get(n, "unchecked") for n in range(1, len(batch) + 1)]

        verdicts += ctx.step(f"{key}:{start}", run)
    for i, claim in enumerate(claims):
        if verdicts[i] == "supported" and missing_numbers(
            claim["text"], claim["evidence"], evidence
        ):
            verdicts[i] = "partial"
    return verdicts


def verify(
    ctx: Context, sentences: list[Sentence], evidence: dict[str, dict], key: str
) -> list[dict]:
    """Check sentences, rewriting weak ones once.

    Returns one dict per sentence: {text, evidence, verdict, original}.
    """
    claims = []
    for sentence in sentences:
        ids = list(
            dict.fromkeys(i.strip(" []") for i in sentence.evidence if i.strip(" []") in evidence)
        )
        claims.append(
            {
                "text": strip_marks(sentence.text),
                "evidence": ids,
                "original": "",
                "verdict": "" if ids else "unsupported",
            }
        )
    cited = [c for c in claims if c["evidence"] and c["text"]]
    for claim, verdict in zip(cited, judge(ctx, cited, evidence, f"{key}:judge"), strict=True):
        claim["verdict"] = verdict

    weak = [c for c in cited if c["verdict"] in ("partial", "unsupported")]
    if weak:

        def rewrite():
            reply = ctx.ask("rewrite", Rewrites, claims=render_claims(weak, evidence))
            by_number = {r.claim: r.text.strip() for r in reply.rewrites}
            return [by_number.get(n) for n in range(1, len(weak) + 1)]

        retry = []
        for claim, text in zip(weak, ctx.step(f"{key}:rewrite", rewrite), strict=True):
            if text == "":
                claim["verdict"] = "unsupported"
            elif text and (text := strip_marks(text)) != claim["text"]:
                claim["original"], claim["text"] = claim["text"], text
                retry.append(claim)
        for claim, verdict in zip(
            retry, judge(ctx, retry, evidence, f"{key}:rejudge"), strict=True
        ):
            claim["verdict"] = verdict

    for claim in claims:
        # A number that appears in no cited quote is never allowed to survive.
        if claim["evidence"] and missing_numbers(claim["text"], claim["evidence"], evidence):
            claim["verdict"] = "unsupported"
    return [c for c in claims if c["text"]]
