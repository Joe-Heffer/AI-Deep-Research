import httpx

from . import Result, SearchError, SearchUnavailable


def search(client: httpx.Client, base_url: str, query: str, limit: int) -> list[Result]:
    try:
        response = client.get(
            f"{base_url.rstrip('/')}/search", params={"q": query, "format": "json"}
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SearchUnavailable(f"SearXNG: {type(exc).__name__}") from exc
    results = [
        Result(title=r.get("title") or "", url=r["url"], snippet=r.get("content") or "")
        for r in data.get("results", [])
        if r.get("url", "").startswith(("http://", "https://"))
    ]
    if not results and data.get("unresponsive_engines"):
        blocked = ", ".join(f"{e[0]} ({e[1]})" for e in data["unresponsive_engines"])
        raise SearchError(f"SearXNG engines unavailable: {blocked}")
    return results[:limit]
