import socket

import aiohttp
import pytest
from multidict import CIMultiDict

from app.docs_ingestion import fetch


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize("url", [
    "http://docs.example.com/", "https://docs.example.com:444/", "https://user@docs.example.com/",
    "https://docs.example.com/?api_key=placeholder", "https://localhost/", "https://host.internal/",
    "https://127.0.0.1/", "https://[::1]/", "https://api.sprites.dev/", "https://host.local/",
    "https://docs.example.com/\n", "https://docs.example.com\\other", "file:///docs",
])
def test_source_policy(url):
    with pytest.raises(fetch.ReviewError):
        fetch.canonical_url(url)


@pytest.mark.parametrize("ip", ["0.0.0.0", "127.0.0.1", "10.0.0.1", "192.168.1.5", "169.254.1.1",
                                "100.64.0.1", "224.0.0.1", "::1", "fd00::1", "fe80::1", "2002::1"])
def test_nonpublic_addresses(ip):
    assert not fetch.routable(ip)


@pytest.mark.anyio
async def test_resolver_returns_only_vetted_numeric_answers(monkeypatch):
    values = ["1.1.1.1", "2606:4700:4700::1111"]

    async def answers(self, host, port, family):
        return [{"hostname": host, "host": ip, "port": port, "flags": socket.AI_NUMERICHOST} for ip in values]

    monkeypatch.setattr(aiohttp.ThreadedResolver, "resolve", answers)
    resolver = fetch.PublicResolver()
    rows = await resolver.resolve("docs.example.com", 443)
    assert [row["host"] for row in rows] == values
    values.append("127.0.0.1")
    with pytest.raises(fetch.ReviewError):
        await resolver.resolve("docs.example.com", 443)
    await resolver.close()


class Reply:
    def __init__(self, status=200, data=b"docs", headers=None, media="text/plain", length=None):
        self.status = status
        self.data = data
        self.headers = CIMultiDict(headers or {})
        self.content_type = media
        self.content_length = length
        self.content = self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def iter_chunked(self, size):
        for start in range(0, len(self.data), size):
            yield self.data[start:start + size]


class Session:
    def __init__(self, routes):
        self.routes = routes
        self.urls = []

    def get(self, url, *, allow_redirects, headers=None):
        assert allow_redirects is False
        self.urls.append(url)
        return self.routes[url]


ORIGIN = "https://docs.example.com"
CDN = "https://guide.example.net"


@pytest.mark.anyio
async def test_each_redirect_requires_review_and_crawl_permission():
    routes = {
        ORIGIN + "/robots.txt": Reply(404),
        ORIGIN + "/start": Reply(302, headers={"Location": CDN + "/guide"}),
        CDN + "/robots.txt": Reply(data=b"User-agent: *\nDisallow: /guide"),
        CDN + "/guide": Reply(data=b"hello"),
    }
    session = Session(routes)
    with pytest.raises(fetch.ReviewError, match="redirect host"):
        await fetch.crawl(session, ORIGIN + "/start", {"docs.example.com"})
    assert session.urls == [ORIGIN + "/robots.txt", ORIGIN + "/start"]
    allowed = {"docs.example.com", "guide.example.net"}
    with pytest.raises(fetch.ReviewError, match="disallows"):
        await fetch.crawl(Session(routes), ORIGIN + "/start", allowed)
    routes[CDN + "/robots.txt"] = Reply(404)
    result = await fetch.crawl(Session(routes), ORIGIN + "/start", allowed)
    assert result.urls == (ORIGIN + "/start", CDN + "/guide")
    assert result.data == b"hello"


@pytest.mark.anyio
@pytest.mark.parametrize("reply", [
    Reply(media="application/octet-stream"), Reply(data=b"x" * (fetch.MAX_BYTES + 1)),
    Reply(headers={"Content-Encoding": "gzip"}), Reply(length=fetch.MAX_BYTES + 1),
    Reply(302, headers={"Location": "/start"}), Reply(302, headers={"Location": "http://docs.example.com/page"}),
    Reply(302), Reply(503),
])
async def test_bounded_fetch_fails_closed(reply):
    session = Session({ORIGIN + "/robots.txt": Reply(404), ORIGIN + "/start": reply})
    with pytest.raises(fetch.ReviewError):
        await fetch.crawl(session, ORIGIN + "/start", {"docs.example.com"})


@pytest.mark.anyio
async def test_redirect_budget():
    routes = {ORIGIN + "/robots.txt": Reply(404)}
    for i in range(5):
        routes[ORIGIN + f"/{i}"] = Reply(302, headers={"Location": f"/{i+1}"})
    session = Session(routes)
    with pytest.raises(fetch.ReviewError, match="Too many"):
        await fetch.crawl(session, ORIGIN + "/0", {"docs.example.com"})
    assert ORIGIN + "/4" not in session.urls
