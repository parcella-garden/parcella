"""
Title and description of a bookmarked page (issue #500, ADR 0156).

The one place Parcella fetches a URL a user typed, so it is built
against SSRF: http/https on ports 80/443 only, every address the host
resolves to must be public, the connection goes to that checked address
(pinned, so a second DNS answer can't swap in an internal one; TLS still
verifies the real host name via SNI), redirects are followed by hand and
checked the same way, and the body is cut off after MAX_BYTES. Only the
<title> and the description meta tags are read; nothing is stored here.
"""
import asyncio
import codecs
import ipaddress
import re
import socket
import urllib.parse
from dataclasses import dataclass
from html.parser import HTMLParser

import httpx

MAX_BYTES = 512 * 1024
TIMEOUT_SECONDS = 5.0
MAX_REDIRECTS = 3
DEFAULT_PORTS = {"http": 80, "https": 443}
TITLE_MAX = 255
DESCRIPTION_MAX = 2000


class PageMetadataError(Exception):
    pass


@dataclass
class PageMetadata:
    title: str = ""
    description: str = ""


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def _public_address(host: str) -> str:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise PageMetadataError(f"cannot resolve {host}") from e
    addresses = sorted({info[4][0] for info in infos})
    if not addresses or not all(_is_public(a) for a in addresses):
        raise PageMetadataError(f"{host} is not a public address")
    return addresses[0]


class _HeadParser(HTMLParser):
    META_KEYS = {"og:title", "twitter:title", "og:description", "description", "twitter:description"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.title = ""
        self._in_title = False
        self._title_done = False

    def handle_starttag(self, tag, attrs):
        if tag == "title" and not self._title_done:
            self._in_title = True
        elif tag == "meta":
            a = {k: v for k, v in attrs if v is not None}
            key = (a.get("property") or a.get("name") or "").strip().lower()
            if key in self.META_KEYS and a.get("content", "").strip():
                self.meta.setdefault(key, a["content"])

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title, self._title_done = False, True

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _clean(text: str, limit: int) -> str:
    return " ".join(text.split())[:limit]


def _encoding(content_type_charset, body: bytes) -> str:
    sniffed = re.search(rb"""<meta[^>]+charset=["']?([\w-]+)""", body[:4096], re.IGNORECASE)
    for name in (content_type_charset, sniffed and sniffed.group(1).decode("ascii")):
        if name:
            try:
                return codecs.lookup(name).name
            except LookupError:
                pass
    return "utf-8"


def parse_page_metadata(html: str) -> PageMetadata:
    parser = _HeadParser()
    parser.feed(html)
    meta = parser.meta
    return PageMetadata(
        title=_clean(meta.get("og:title") or parser.title or meta.get("twitter:title", ""), TITLE_MAX),
        description=_clean(meta.get("og:description") or meta.get("description")
                           or meta.get("twitter:description", ""), DESCRIPTION_MAX),
    )


async def fetch_page_metadata(url: str) -> PageMetadata:
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=False, trust_env=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            parts = urllib.parse.urlsplit(url)
            try:
                port = parts.port or DEFAULT_PORTS.get(parts.scheme)
            except ValueError as e:
                raise PageMetadataError("invalid port") from e
            if parts.scheme not in DEFAULT_PORTS or not parts.hostname or port != DEFAULT_PORTS[parts.scheme]:
                raise PageMetadataError("only http/https on the default port")
            try:  # IDN -> ASCII, the form a Host header and SNI need
                hostname = parts.hostname.encode("idna").decode("ascii") if not parts.hostname.isascii() else parts.hostname
            except UnicodeError as e:
                raise PageMetadataError("invalid host name") from e
            address = await _public_address(hostname)
            host = f"[{address}]" if ":" in address else address
            pinned = urllib.parse.urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))
            request = client.build_request(
                "GET", pinned,
                headers={"Host": f"[{hostname}]" if ":" in hostname else hostname, "User-Agent": "Parcella", "Accept": "text/html,application/xhtml+xml"},
                extensions={"sni_hostname": hostname} if parts.scheme == "https" else {},
            )
            try:
                response = await client.send(request, stream=True)
            except httpx.HTTPError as e:
                raise PageMetadataError(f"request failed: {e.__class__.__name__}") from e
            try:
                if response.is_redirect and response.headers.get("location"):
                    url = urllib.parse.urljoin(url, response.headers["location"])
                    continue
                content_type = response.headers.get("content-type", "").lower()
                if response.status_code != 200 or "html" not in content_type:
                    raise PageMetadataError(f"not an HTML page ({response.status_code})")
                body = b""
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) >= MAX_BYTES:
                        break
            except httpx.HTTPError as e:
                raise PageMetadataError(f"request failed: {e.__class__.__name__}") from e
            finally:
                await response.aclose()
            body = body[:MAX_BYTES]
            return parse_page_metadata(body.decode(_encoding(response.charset_encoding, body), errors="replace"))
    raise PageMetadataError("too many redirects")
