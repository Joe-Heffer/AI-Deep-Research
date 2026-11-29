"""Combine web, academic and fallback search for one query."""

from collections.abc import Callable
from itertools import zip_longest

import httpx

from ..net import USER_AGENT
from . import Result, SearchError, SearchUnavailable, arxiv, fallback, openalex, searxng


class Searcher:
    def __init__(self, cfg: dict, academic: bool):
        self.cfg = cfg
        self.academic = academic
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60, trust_env=False)

    def _try(self, fn: Callable[[], list[Result]], errors: list[SearchError]) -> list[Result]:
        try:
            return fn()
        except SearchError as exc:
            errors.append(exc)
            return []

    def search(self, query: str, limit: int) -> tuple[list[Result], list[str]]:
        """Return (interleaved results, warnings).

        Raises if web search is unreachable with no fallback, or if it failed and
        nothing else returned results.
        """
        errors: list[SearchError] = []
        web = self._try(
            lambda: searxng.search(self.client, self.cfg["searxng_url"], query, limit), errors
        )
        web_failed = bool(errors)
        if len(web) < self.cfg["fallback_below"]:
            for name in fallback.configured(self.cfg["fallback"]):
                extra = self._try(
                    lambda name=name: fallback.search(self.client, name, query, limit), errors
                )
                web += extra
                if extra:
                    break
        if not web and any(isinstance(e, SearchUnavailable) for e in errors):
            raise SearchUnavailable("; ".join(map(str, errors)))
        lists = [web[0::2], web[1::2]]  # twice as many web results as per academic source
        if self.academic:
            half = max(2, limit // 2)
            lists.append(self._try(lambda: arxiv.search(self.client, query, half), errors))
            lists.append(self._try(lambda: openalex.search(self.client, query, half), errors))
        merged = [r for group in zip_longest(*lists) for r in group if r is not None]
        # An empty answer is a valid result; only a broken web search is worth retrying.
        if not merged and web_failed:
            raise SearchError("; ".join(map(str, errors)))
        return merged, [str(e) for e in errors]
