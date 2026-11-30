import time
import xml.etree.ElementTree as ET

import httpx

from . import Result, SearchError

ATOM = "{http://www.w3.org/2005/Atom}"
STOPWORDS = set(
    "a an and are as at be by for from how in is it of on or that the to vs what "
    "when which who why with does do can".split()
)
_last = 0.0


def build_query(query: str) -> str:
    words = [
        w
        for w in "".join(c if c.isalnum() else " " for c in query.lower()).split()
        if w not in STOPWORDS
    ]
    return " AND ".join(f"all:{w}" for w in words[:5])


def parse(xml: str) -> list[Result]:
    results = []
    for entry in ET.fromstring(xml).findall(f"{ATOM}entry"):
        ident = (entry.findtext(f"{ATOM}id") or "").split("/abs/")[-1]
        title = " ".join((entry.findtext(f"{ATOM}title") or "").split())
        summary = " ".join((entry.findtext(f"{ATOM}summary") or "").split())
        year = (entry.findtext(f"{ATOM}published") or "")[:4]
        if ident and summary:
            results.append(
                Result(
                    title=f"{title} (arXiv, {year})",
                    url=f"https://arxiv.org/pdf/{ident}",
                    snippet=summary[:300],
                    source="arxiv",
                    text=summary,
                )
            )
    return results


def search(client: httpx.Client, query: str, limit: int) -> list[Result]:
    global _last
    terms = build_query(query)
    if not terms:
        return []
    time.sleep(max(0.0, _last + 3.0 - time.monotonic()))  # arXiv asks for 1 request / 3 s
    _last = time.monotonic()
    try:
        response = client.get(
            "https://export.arxiv.org/api/query",
            params={"search_query": terms, "max_results": limit, "sortBy": "relevance"},
        )
        response.raise_for_status()
        return parse(response.text)
    except (httpx.HTTPError, ET.ParseError) as exc:
        raise SearchError(f"arXiv: {type(exc).__name__}") from exc
