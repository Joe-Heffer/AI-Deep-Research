import httpx
import pytest

from deep_research.search import SearchError, SearchUnavailable, arxiv, openalex, searxng
from deep_research.search.router import Searcher

from .conftest import json_response

ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>http://arxiv.org/abs/1706.03762v7</id><published>2017-06-12T00:00:00Z</published>
<title>Attention Is
 All You Need</title><summary>We propose the Transformer.</summary></entry></feed>"""
CFG = {"searxng_url": "http://127.0.0.1:8888", "fallback": ["brave"], "fallback_below": 3}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_arxiv_parse_and_query():
    result = arxiv.parse(ATOM)[0]
    assert result.url == "https://arxiv.org/pdf/1706.03762v7"
    assert result.title == "Attention Is All You Need (arXiv, 2017)"
    assert arxiv.build_query("What is the Transformer?") == "all:transformer"


def test_openalex_abstract_rebuilt():
    data = {
        "results": [
            {
                "display_name": "T",
                "publication_year": 2020,
                "doi": "https://doi.org/x",
                "abstract_inverted_index": {"world": [1], "hello": [0]},
            }
        ]
    }
    assert openalex.parse(data)[0].text == "hello world"


def test_searxng_all_engines_blocked_is_an_error():
    body = {"results": [], "unresponsive_engines": [["google", "CAPTCHA"]]}
    with pytest.raises(SearchError, match="CAPTCHA"):
        searxng.search(client(lambda r: json_response(body)), CFG["searxng_url"], "q", 5)


def test_fallback_only_used_with_key(monkeypatch):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if request.url.host == "127.0.0.1":
            return json_response({"results": []})
        return json_response({"web": {"results": [{"title": "b", "url": "https://b.test"}]}})

    searcher = Searcher(CFG, academic=False)
    searcher.client = client(handler)
    assert searcher.search("q", 5)[0] == [] and hosts == ["127.0.0.1"]
    monkeypatch.setenv("BRAVE_API_KEY", "k")
    assert searcher.search("q", 5)[0][0].source == "brave"


def test_unreachable_searxng_raises():
    def handler(request):
        raise httpx.ConnectError("down")

    searcher = Searcher(CFG, academic=False)
    searcher.client = client(handler)
    with pytest.raises(SearchUnavailable):
        searcher.search("q", 5)


def test_no_results_is_not_an_error_just_because_a_side_source_failed(monkeypatch):
    def handler(request):
        if request.url.host == "api.openalex.org":
            return httpx.Response(429)
        if request.url.host == "export.arxiv.org":
            return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom"/>')
        return json_response({"results": []})

    monkeypatch.setattr("deep_research.search.arxiv._last", float("-inf"))
    searcher = Searcher(CFG, academic=True)
    searcher.client = client(handler)
    results, warnings = searcher.search("q words", 5)
    assert results == [] and "OpenAlex" in warnings[0]
