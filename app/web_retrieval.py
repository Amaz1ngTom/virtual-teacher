from __future__ import annotations

import re
import ipaddress
import socket
import threading
import time
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests


class _ReadableHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self._ignored = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._ignored += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._ignored:
            self._ignored -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._ignored:
            return
        text = " ".join(data.split())
        if not text:
            return
        self.text_parts.append(text)
        if self._in_title:
            self.title_parts.append(text)


class _SearchResultsHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        values = dict(attrs)
        href = values.get("href") or ""
        class_name = values.get("class") or ""
        if "result__a" not in class_name or not href:
            return
        parsed = urlparse(href)
        if parsed.netloc.endswith("duckduckgo.com"):
            href = unquote(parse_qs(parsed.query).get("uddg", [""])[0])
        if href.startswith(("http://", "https://")) and href not in self.links:
            self.links.append(href)


def _allowed_host(url: str, domains: tuple[str, ...]) -> bool:
    hostname = (urlparse(url).hostname or "").lower()
    return any(
        hostname == domain or hostname.endswith(f".{domain}")
        for domain in domains
    )


def _safe_public_url(url: str) -> bool:
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not hostname:
        return False
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        return False
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(hostname, parsed.port or 443)}
    except OSError:
        return False
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        if not ip.is_global:
            return False
    return True


class OfficialWebRetriever:
    """Platform-level web retriever with optional per-scene domain limits."""

    def __init__(self, ttl_seconds: int = 600) -> None:
        self.ttl_seconds = ttl_seconds
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": "VirtualAvatarAgent/0.2 (+local educational demo)"}
        )
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def _fetch(self, url: str, domains: tuple[str, ...]) -> dict[str, Any]:
        if domains:
            if not _allowed_host(url, domains):
                raise ValueError("Page is outside the scene domain allowlist")
        elif not _safe_public_url(url):
            raise ValueError("Page is not a safe public web URL")
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(url)
            if cached and now - cached[0] < self.ttl_seconds:
                return dict(cached[1])
        response = self.session.get(url, timeout=12)
        response.raise_for_status()
        if domains and not _allowed_host(response.url, domains):
            raise ValueError("Page redirected outside the scene domain allowlist")
        if not domains and not _safe_public_url(response.url):
            raise ValueError("Page redirected to a non-public address")
        response.encoding = response.apparent_encoding or response.encoding
        parser = _ReadableHTML()
        parser.feed(response.text)
        text = re.sub(r"\s+", " ", " ".join(parser.text_parts)).strip()
        record = {
            "title": " ".join(parser.title_parts).strip() or "联网网页",
            "url": response.url,
            "text": text[:24_000],
            "source_type": "web",
        }
        with self._lock:
            self._cache[url] = (now, record)
        return dict(record)

    def search(
        self,
        persona_id: str,
        query: str,
        domains: tuple[str, ...],
        top_k: int = 2,
        seed_urls: tuple[str, ...] = (),
    ) -> list[dict[str, Any]]:
        del persona_id  # Scene behavior is supplied as configuration, not code branches.
        results: list[dict[str, Any]] = []
        candidates = list(seed_urls)
        if len(candidates) < top_k:
            scoped_query = query.strip()
            if domains:
                scoped_query = f"{scoped_query} " + " OR ".join(f"site:{domain}" for domain in domains)
            search_url = f"https://html.duckduckgo.com/html/?q={quote_plus(scoped_query)}"
            try:
                response = self.session.get(search_url, timeout=12)
                response.raise_for_status()
                parser = _SearchResultsHTML()
                parser.feed(response.text)
                candidates.extend(parser.links)
            except (OSError, requests.RequestException, ValueError):
                pass
        seen: set[str] = set()
        for url in candidates:
            if url in seen or len(results) >= top_k:
                continue
            seen.add(url)
            try:
                record = self._fetch(url, domains)
            except (OSError, requests.RequestException, ValueError):
                continue
            if record["text"]:
                results.append(record)
        return results


def format_web_context(results: list[dict[str, Any]]) -> str:
    if not results:
        return ""
    blocks = []
    for item in results:
        blocks.append(
            f"[联网网页｜{item['title']}｜{item['url']}]\n{item['text']}"
        )
    return "\n\n".join(blocks)
