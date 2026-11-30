"""Guarded page fetching: public addresses only, bounded size, polite."""

import ipaddress
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "deep-research/0.1 (personal research tool)"
MAX_BYTES = 15_000_000
MAX_REDIRECTS = 5
ALLOWED_TYPES = ("text/html", "application/xhtml+xml", "text/plain", "application/pdf")


class FetchError(RuntimeError):
    pass


@dataclass
class Page:
    url: str
    content_type: str
    body: bytes


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_url(url: str, resolve=socket.getaddrinfo) -> None:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise FetchError("malformed URL") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("only http(s) URLs are allowed")
    if parts.username or parts.password:
        raise FetchError("URLs with credentials are not allowed")
    if port not in (None, 80, 443):
        raise FetchError("non-standard port")
    try:
        infos = resolve(parts.hostname, port or 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise FetchError(f"cannot resolve {parts.hostname}") from exc
    if not infos or not all(is_public_ip(info[4][0]) for info in infos):
        raise FetchError("address is not public")


class Fetcher:
    def __init__(
        self,
        delay: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        resolve=socket.getaddrinfo,
    ):
        self.delay = delay
        self.resolve = resolve
        self.client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=30,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        )
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def _wait(self, host: str) -> None:
        pause = self._last.get(host, 0) + self.delay - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        self._last[host] = time.monotonic()

    def _get(self, url: str, max_bytes: int, types: tuple[str, ...] | None, robots: bool) -> Page:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url, self.resolve)
            if robots and not self._allowed(url):
                raise FetchError("disallowed by robots.txt")
            self._wait(urlsplit(url).hostname or "")
            try:
                with self.client.stream("GET", url) as response:
                    # Re-check the address actually connected to (DNS may have changed).
                    stream = response.extensions.get("network_stream")
                    peer = stream.get_extra_info("server_addr") if stream else None
                    if peer and not is_public_ip(peer[0]):
                        raise FetchError("address is not public")
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    if response.status_code != 200:
                        raise FetchError(f"HTTP {response.status_code}")
                    ctype = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    if types and ctype not in types:
                        raise FetchError(f"unsupported content type {ctype or '(none)'}")
                    body = bytearray()
                    deadline = time.monotonic() + 120
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > max_bytes:
                            raise FetchError("page too large")
                        if time.monotonic() > deadline:
                            raise FetchError("download too slow")
                    return Page(url, ctype, bytes(body))
            except (httpx.HTTPError, httpx.InvalidURL) as exc:
                raise FetchError(f"request failed: {type(exc).__name__}") from exc
        raise FetchError("too many redirects")

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser = RobotFileParser()
            try:
                page = self._get(f"{origin}/robots.txt", 500_000, None, robots=False)
                parser.parse(page.body.decode("utf-8", "replace").splitlines())
            except FetchError:
                parser.parse([])  # no readable robots.txt means no restrictions
            self._robots[origin] = parser
        return self._robots[origin].can_fetch(USER_AGENT, url)

    def fetch(self, url: str) -> Page:
        return self._get(url, MAX_BYTES, ALLOWED_TYPES, robots=True)
