"""Free search + fetch providers (the Oxylabs replacement).

The reference project pays Oxylabs for /v1/search and /v1/scrape. This module
replaces both with keyless, free plumbing:

  search -> DuckDuckGo's lite endpoint, falling back to Google News RSS
            (a LADDER: two independent free sources beat one)
  fetch  -> plain urllib GET + a stdlib HTML-to-text extractor

Honest limits, stated up front (rule: never fake what the free tier can't do):
  - Both DDG endpoints are UNOFFICIAL and can serve a challenge page
    (live-caught 2026-12-20: html.duckduckgo.com anomaly-blocked this
    client while lite.duckduckgo.com answered - hence lite as default
    AND the RSS fallback). Failures surface as class names only.
  - There is NO JavaScript rendering (Oxylabs's run_js). A JS-only SPA
    yields thin text; the pipeline then leans on search snippets.

TLS note (live-caught, same day): Windows' lazy intermediate-cert store made
stdlib verification fail on perfectly valid sites, so every urlopen here uses
a certifi-backed SSLContext - never verification turned OFF.

All providers sit behind Protocols so tests (and the pipeline) never need
the network - FixtureSearchProvider / FixtureFetchProvider are the seam.
"""

from __future__ import annotations

import logging
import re
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Protocol

import certifi

logger = logging.getLogger(__name__)

# A generic client name - deliberately carries no user-identifying details.
USER_AGENT = "Mozilla/5.0 (compatible; lead-enrichment-demo/0.1)"
MAX_DOWNLOAD_BYTES = 2_000_000  # cap a hostile/huge page before parsing

_SSL_CTX = ssl.create_default_context(cafile=certifi.where())


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str


class SearchProvider(Protocol):
    def search(self, query: str, max_results: int = 5) -> list[SearchHit]: ...


class FetchProvider(Protocol):
    def fetch(self, url: str) -> str: ...


# ---------------------------------------------------------------------------
# DuckDuckGo HTML search (free, keyless)
# ---------------------------------------------------------------------------

def _clean_ddg_url(href: str) -> str:
    """DDG result links are often redirects (/l/?uddg=<encoded-real-url>)."""
    if "duckduckgo.com/l/" in href or href.startswith("/l/"):
        query = urllib.parse.urlparse(href).query
        params = urllib.parse.parse_qs(query)
        real = params.get("uddg", [""])[0]
        if real:
            return real
    if href.startswith("//"):
        return "https:" + href
    return href


class _DDGResultParser(HTMLParser):
    """Tolerant parser for BOTH DDG result flavors (unofficial markup):

      html.duckduckgo.com:  <a class="result__a">Title</a>
                            <a class="result__snippet">snippet</a>
      lite.duckduckgo.com:  <a class="result-link">Title</a>
                            <td class="result-snippet">snippet</td>
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hits: list[SearchHit] = []
        self._current: dict | None = None
        self._in_title = False
        self._snippet_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        cls = a.get("class", "")
        if tag == "a" and ("result__a" in cls or "result-link" in cls):
            self._flush()
            self._current = {"url": _clean_ddg_url(a.get("href", "")), "title": "", "snippet": ""}
            self._in_title = True
        elif ("result__snippet" in cls or "result-snippet" in cls) and self._current is not None:
            self._snippet_tag = tag

    def handle_endtag(self, tag: str) -> None:
        if self._in_title and tag == "a":
            self._in_title = False
        elif self._snippet_tag is not None and tag == self._snippet_tag:
            self._snippet_tag = None
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._current is None:
            return
        if self._in_title:
            self._current["title"] += data
        elif self._snippet_tag is not None:
            self._current["snippet"] += data

    def _flush(self) -> None:
        if self._current is not None and self._current["url"]:
            self.hits.append(
                SearchHit(
                    url=self._current["url"],
                    title=" ".join(self._current["title"].split()),
                    snippet=" ".join(self._current["snippet"].split()),
                )
            )
        self._current = None

    def close(self) -> None:  # flush a trailing snippet-less result
        super().close()
        self._flush()


def parse_ddg_html(html: str, max_results: int = 5) -> list[SearchHit]:
    parser = _DDGResultParser()
    parser.feed(html)
    parser.close()
    return parser.hits[:max_results]


class DuckDuckGoSearchProvider:
    """Free search via DDG's lite endpoint. Unofficial - may rate-limit.

    lite.duckduckgo.com is the default because the html.* flavor
    anomaly-blocked this client in the live drill while lite answered.
    """

    ENDPOINT = "https://lite.duckduckgo.com/lite/"

    def __init__(self, timeout: float = 20.0, endpoint: str | None = None) -> None:
        self.timeout = timeout
        self.endpoint = endpoint or self.ENDPOINT

    def search(self, query: str, max_results: int = 5) -> list[SearchHit]:
        data = urllib.parse.urlencode({"q": query}).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint,
            data=data,
            headers={
                "User-Agent": USER_AGENT,
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CTX) as resp:
            html = resp.read(MAX_DOWNLOAD_BYTES).decode("utf-8", errors="replace")
        return parse_ddg_html(html, max_results=max_results)


# ---------------------------------------------------------------------------
# Google News RSS (free, keyless, stable XML - the news-shaped fallback)
# ---------------------------------------------------------------------------

def parse_gnews_rss(xml_text: str, max_results: int = 5) -> list[SearchHit]:
    root = ET.fromstring(xml_text)
    hits: list[SearchHit] = []
    for item in root.iter("item"):
        url = (item.findtext("link") or "").strip()
        if not url:
            continue
        title = " ".join((item.findtext("title") or "").split())
        # description is HTML - strip it to text for the snippet
        snippet = " ".join(html_to_text(item.findtext("description") or "").split())
        hits.append(SearchHit(url=url, title=title, snippet=snippet[:400]))
        if len(hits) >= max_results:
            break
    return hits


class GoogleNewsRSSProvider:
    """Company-news search via Google News RSS - keyless and markup-stable
    (it is a published feed format, not scraped HTML). Links are
    news.google.com redirect URLs; they are still honest, clickable sources."""

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def search(self, query: str, max_results: int = 5) -> list[SearchHit]:
        q = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CTX) as resp:
            xml_text = resp.read(MAX_DOWNLOAD_BYTES).decode("utf-8", errors="replace")
        return parse_gnews_rss(xml_text, max_results=max_results)


class LadderSearchProvider:
    """Two free sources beat one: try primary; empty OR exploded -> fallback.

    A challenge page parses to zero hits, so 'empty' and 'error' both walk
    down the ladder - only both legs dead returns the honest empty list.
    """

    def __init__(self, primary: SearchProvider, fallback: SearchProvider) -> None:
        self.primary = primary
        self.fallback = fallback

    def search(self, query: str, max_results: int = 5) -> list[SearchHit]:
        try:
            hits = self.primary.search(query, max_results)
        except Exception as exc:
            logger.warning("primary search failed (%s); using fallback", type(exc).__name__)
            hits = []
        if hits:
            return hits
        return self.fallback.search(query, max_results)


# ---------------------------------------------------------------------------
# Plain fetch + HTML-to-text (the scrape replacement, no JS)
# ---------------------------------------------------------------------------

_SKIP_CONTENT = frozenset({"script", "style", "noscript", "template", "head", "svg"})
_BLOCK_TAGS = frozenset(
    {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_CONTENT:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_CONTENT and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0 and data.strip():
            self._chunks.append(data)


def html_to_text(html: str) -> str:
    """Strip markup to readable text: scripts/styles gone, blocks newline-split."""
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    text = "".join(extractor._chunks)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class UrllibFetchProvider:
    """GET a page and return readable text. No JS rendering - honest limit."""

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def fetch(self, url: str) -> str:
        scheme = urllib.parse.urlparse(url).scheme.lower()
        if scheme not in ("http", "https"):
            raise ValueError(f"refusing non-http(s) scheme: {scheme or '<none>'}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CTX) as resp:
            raw = resp.read(MAX_DOWNLOAD_BYTES)
        html = raw.decode("utf-8", errors="replace")
        return html_to_text(html)


# ---------------------------------------------------------------------------
# Fixtures - the zero-network test/demo seam
# ---------------------------------------------------------------------------

class FixtureSearchProvider:
    """Canned results keyed by exact query; unknown query -> honest empty list."""

    def __init__(self, fixtures: dict[str, list[SearchHit]]) -> None:
        self.fixtures = fixtures

    def search(self, query: str, max_results: int = 5) -> list[SearchHit]:
        return list(self.fixtures.get(query, []))[:max_results]


class FixtureFetchProvider:
    """Canned page text keyed by url; unknown url -> KeyError (provider failure)."""

    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages

    def fetch(self, url: str) -> str:
        return self.pages[url]
