import httpx

from ..config import secret
from . import Result, SearchError


def abstract(index: dict[str, list[int]] | None) -> str:
    """OpenAlex stores abstracts as word -> positions."""
    if not index:
        return ""
    words = sorted((pos, word) for word, positions in index.items() for pos in positions)
    return " ".join(word for _, word in words)


def parse(data: dict) -> list[Result]:
    results = []
    for work in data.get("results", []):
        text = abstract(work.get("abstract_inverted_index"))
        oa = work.get("open_access") or {}
        url = oa.get("oa_url") or work.get("doi") or work.get("id")
        if text and url:
            title = work.get("display_name") or ""
            results.append(
                Result(
                    title=f"{title} ({work.get('publication_year') or 'n.d.'})",
                    url=url,
                    snippet=text[:300],
                    source="openalex",
                    text=text,
                )
            )
    return results


def search(client: httpx.Client, query: str, limit: int) -> list[Result]:
    params: dict = {"search": query, "per-page": limit}
    if key := secret("OPENALEX_API_KEY"):
        params["api_key"] = key
    try:
        response = client.get("https://api.openalex.org/works", params=params)
        response.raise_for_status()
        return parse(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise SearchError(f"OpenAlex: {type(exc).__name__}") from exc
