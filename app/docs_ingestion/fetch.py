import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

import aiohttp
from protego import Protego

AGENT = "DayOnePreflight"
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
MEDIA = {"text/html", "text/plain", "text/markdown", "application/xhtml+xml"}
DENIED = {"api.sprites.dev", "api.machines.dev", "api.fly.io", "fly-api.fly.io", "gateway.sprites.dev"}
LOCAL_SUFFIXES = (".internal", ".localhost", ".local", ".localdomain", ".lan", ".home.arpa")
LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


class ReviewError(ValueError):
    pass


class RedirectScopeError(ReviewError):
    pass


def public_host(value: str) -> str:
    try:
        host = value.rstrip(".").encode("idna").decode().lower()
    except UnicodeError as error:
        raise ReviewError("Invalid documentation host") from error
    parts = host.split(".")
    if (len(parts) < 2 or len(host) > 253 or not parts[-1][:1].isalpha()
            or not all(LABEL.fullmatch(part) for part in parts) or host in DENIED or host.endswith(LOCAL_SUFFIXES)):
        raise ReviewError("A public documentation hostname is required")
    return host


def canonical_url(value: str) -> str:
    if len(value) > 2048 or "\\" in value or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise ReviewError("Invalid documentation URL")
    try:
        url = urlsplit(value)
        if (url.scheme != "https" or url.username is not None or url.port not in (None, 443)
                or not url.hostname or "%" in url.netloc):
            raise ReviewError("Use a credential-free HTTPS URL on port 443")
        host = public_host(url.hostname)
    except ValueError as error:
        raise ReviewError("Invalid public HTTPS documentation URL") from error
    for key, _ in parse_qsl(url.query, keep_blank_values=True):
        if re.search(r"token|secret|password|signature|credential|(?:api[_-]?)?key$|^sig$|^auth$|^code$", key, re.I):
            raise ReviewError("Remove credentials and signed query parameters")
    return urlunsplit(("https", host, url.path or "/", url.query, ""))


def routable(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if not ip.is_global or ip.is_multicast or ip.is_reserved or "%" in address:
        return False
    if ip.version == 6:
        return ip in ipaddress.IPv6Network("2000::/3") and ip.sixtofour is None and ip.teredo is None
    return True


class PublicResolver(aiohttp.ThreadedResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        public_host(host)
        answers = await super().resolve(host, port, family)
        if not answers or not all(routable(row["host"]) for row in answers):
            raise ReviewError("Documentation host resolved to a restricted address")
        return answers


@dataclass(frozen=True)
class Snapshot:
    urls: tuple[str, ...]
    media: str
    data: bytes


async def read_body(response, cap):
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ReviewError("Unsupported document encoding")
    if response.content_length is not None and response.content_length > cap:
        raise ReviewError("Document exceeds the byte limit")
    data = bytearray()
    async for chunk in response.content.iter_chunked(16384):
        if len(data) + len(chunk) > cap:
            raise ReviewError("Document exceeds the byte limit")
        data.extend(chunk)
    return bytes(data)


async def crawl(session, url, allowed):
    chain = []
    rules = {}
    for _ in range(MAX_REDIRECTS + 1):
        host = urlsplit(url).hostname
        if host not in allowed:
            raise RedirectScopeError("Unreviewed redirect host")
        if url in chain:
            raise ReviewError("Documentation redirect loop")
        chain.append(url)
        if host not in rules:
            async with session.get(f"https://{host}/robots.txt", allow_redirects=False) as response:
                if response.status in (404, 410):
                    rules[host] = Protego.parse("")
                elif response.status == 200:
                    body = await read_body(response, 512000)
                    rules[host] = Protego.parse(body.decode("utf-8", "replace"))
                else:
                    raise ReviewError("Could not establish crawl permission")
        if not rules[host].can_fetch(url, AGENT):
            raise ReviewError("The source disallows this crawler")
        async with session.get(url, allow_redirects=False, headers={"Accept": "text/markdown,text/html;q=0.9,text/plain;q=0.8"}) as response:
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location:
                    raise ReviewError("Missing redirect destination")
                try:
                    url = canonical_url(urljoin(url, location))
                except ValueError as error:
                    raise ReviewError("Invalid redirect destination") from error
                continue
            if response.status != 200 or response.content_type not in MEDIA:
                raise ReviewError("Source must return a successful text document")
            return Snapshot(tuple(chain), response.content_type, await read_body(response, MAX_BYTES))
    raise ReviewError("Too many documentation redirects")


async def fetch(source: str, redirect_hosts: list[str]) -> Snapshot:
    url = canonical_url(source)
    allowed = {urlsplit(url).hostname, *(public_host(host) for host in redirect_hosts)}
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), use_dns_cache=False)
    try:
        async with asyncio.timeout(18), aiohttp.ClientSession(
            connector=connector, trust_env=False, auto_decompress=False, cookie_jar=aiohttp.DummyCookieJar(),
            headers={"User-Agent": AGENT, "Accept-Encoding": "identity"},
        ) as session:
            return await crawl(session, url, allowed)
    except (aiohttp.ClientError, OSError, TimeoutError) as error:
        raise ReviewError("Documentation fetch failed or timed out") from error
