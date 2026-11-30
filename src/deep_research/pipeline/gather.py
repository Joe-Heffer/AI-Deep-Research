"""Search and fetch."""

import hashlib

from ..fetch import extract_text
from ..net import FetchError
from ..text import canonical_url
from .context import Context

MIN_PAGE_CHARS = 200


def key_for(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def search(ctx: Context, query: str) -> dict:
    def run():
        results, warnings = ctx.searcher.search(query, ctx.budget["results"])
        return {"query": query, "results": [r.dict() for r in results], "warnings": warnings}

    found = ctx.step(f"search:{key_for(query.lower())}", run)
    return found


def fetch(ctx: Context, result: dict) -> dict:
    """Download one search result. Failures are saved too, so they are not retried."""

    def run():
        error = ""
        try:
            page = ctx.fetcher.fetch(result["url"])
            title, text = extract_text(page)
            if len(text) >= MIN_PAGE_CHARS:
                return {
                    "ok": True,
                    "url": result["url"],
                    "text": text,
                    "kind": "full",
                    "title": result["title"] or title,
                }
            error = "no readable text"
        except FetchError as exc:
            error = str(exc)
        if len(result.get("text", "")) >= MIN_PAGE_CHARS:
            return {
                "ok": True,
                "url": result["url"],
                "text": result["text"],
                "kind": "abstract",
                "title": result["title"],
            }
        return {"ok": False, "url": result["url"], "error": error}

    return ctx.step(f"fetch:{key_for(canonical_url(result['url']))}", run)
