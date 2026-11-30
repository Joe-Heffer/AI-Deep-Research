"""Optional cloud search APIs. Inactive unless their key is set."""

import httpx

from ..config import secret
from . import Result, SearchError


def brave(client: httpx.Client, query: str, limit: int, key: str) -> list[Result]:
    response = client.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": query, "count": min(limit, 20)},
        headers={"X-Subscription-Token": key},
    )
    response.raise_for_status()
    return [
        Result(r.get("title", ""), r["url"], r.get("description", ""), "brave")
        for r in response.json().get("web", {}).get("results", [])
    ]


def tavily(client: httpx.Client, query: str, limit: int, key: str) -> list[Result]:
    response = client.post(
        "https://api.tavily.com/search",
        json={"query": query, "max_results": min(limit, 20)},
        headers={"Authorization": f"Bearer {key}"},
    )
    response.raise_for_status()
    return [
        Result(r.get("title", ""), r["url"], r.get("content", ""), "tavily")
        for r in response.json().get("results", [])
    ]


PROVIDERS = {"brave": (brave, "BRAVE_API_KEY"), "tavily": (tavily, "TAVILY_API_KEY")}


def configured(names: list[str]) -> list[str]:
    return [n for n in names if n in PROVIDERS and secret(PROVIDERS[n][1])]


def search(client: httpx.Client, name: str, query: str, limit: int) -> list[Result]:
    function, variable = PROVIDERS[name]
    try:
        return function(client, query, limit, secret(variable))
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise SearchError(f"{name}: {type(exc).__name__}") from exc
