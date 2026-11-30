"""Pull verbatim, checked quotes out of a page."""

from ..text import chunk, find_quote, rank
from .context import Context
from .gather import key_for
from .schemas import Extraction

MAX_CHUNK_CHARS = 3000
MAX_QUOTE_CHARS = 900


def extract(ctx: Context, page: dict, subquestion: str, query: str) -> dict:
    """Return {"quotes": [{quote, point}], "rejected": n}."""

    def run():
        chunks = [c[:MAX_CHUNK_CHARS] for c in chunk(page["text"])]
        picked = sorted(
            rank(f"{ctx.question} {subquestion} {query}", chunks, ctx.budget["chunks_per_page"])
        )
        passages = [chunks[i] for i in picked]
        reply = ctx.ask(
            "extract",
            Extraction,
            question=ctx.question,
            subquestion=subquestion,
            title=page["title"],
            passages="\n\n[...]\n\n".join(passages),
            limit=5,
        )
        quotes, rejected = [], 0
        for item in reply.quotes:
            found = next(
                (f for p in passages if (f := find_quote(item.quote, p)) is not None), None
            )
            if found and len(found) <= MAX_QUOTE_CHARS:
                quotes.append({"quote": found, "point": item.point})
            else:
                rejected += 1
        return {"quotes": quotes, "rejected": rejected}

    return ctx.step(f"extract:{key_for(page['url'])}", run)
