import socket

import httpx
import pytest

from deep_research.net import Fetcher, FetchError, check_url

from .conftest import public_resolver


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
        "file:///etc/passwd",
        "ftp://example.com/",
        "http://user:pw@example.com/",
        "http://example.com:8888/",
    ],
)
def test_blocked_urls(url):
    def resolve(host, port, **kw):
        if host == "example.com":
            return public_resolver(host, port)
        return socket.getaddrinfo(host, port, **kw)

    with pytest.raises(FetchError):
        check_url(url, resolve)


def fetcher(handler):
    return Fetcher(delay=0, transport=httpx.MockTransport(handler), resolve=public_resolver)


def test_redirect_to_private_address_blocked():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    f = Fetcher(
        delay=0,
        transport=httpx.MockTransport(handler),
        resolve=lambda h, p, **k: (
            socket.getaddrinfo(h, p, **k) if h == "127.0.0.1" else public_resolver(h, p)
        ),
    )
    with pytest.raises(FetchError, match="not public"):
        f.fetch("https://site.test/page")


def test_robots_respected():
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        return httpx.Response(200, text="ok", headers={"content-type": "text/plain"})

    f = fetcher(handler)
    assert f.fetch("https://site.test/public").body == b"ok"
    with pytest.raises(FetchError, match="robots"):
        f.fetch("https://site.test/private/x")


def test_type_and_size_limits(monkeypatch):
    def handler(request):
        if request.url.path == "/bin":
            return httpx.Response(200, content=b"x", headers={"content-type": "application/zip"})
        return httpx.Response(200, content=b"x" * 100, headers={"content-type": "text/plain"})

    monkeypatch.setattr("deep_research.net.MAX_BYTES", 10)
    f = fetcher(handler)
    with pytest.raises(FetchError, match="content type"):
        f.fetch("https://site.test/bin")
    with pytest.raises(FetchError, match="too large"):
        f.fetch("https://site.test/big")
