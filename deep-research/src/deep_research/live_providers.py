"""Live (keyless) search + fetch providers — the P7 end-to-end legs.

Deliberately a per-project COPY of lead-enrichment's proven free stack (the
no-shared-libs house rule), adapted to deep-research's provider Protocols:

  search -> DuckDuckGo lite endpoint, falling back to Google News RSS
            (a LADDER: empty OR error walks down — a challenge page parses to
            zero hits, so both failure shapes descend)
  fetch  -> plain urllib GET + stdlib HTML-to-text (NO JavaScript rendering)

Honest limits (lead-enrichment's live catches carried over, 2026-12-20):
  - DDG endpoints are unofficial and can anomaly-block; lite answered when
    html.* refused, hence lite as default AND the RSS fallback.
  - Windows' lazy intermediate-cert store breaks stdlib TLS on valid sites:
    every urlopen uses a certifi-backed SSLContext — verification never OFF.
"""

from __future__ import annotations

import logging
import re
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import certifi

from .tools import SearchHit

logger = logging.getLogger(__name__)

# Generic client name - deliberately no user-identifying details.
USER_AGENT = "Mozilla/5.0 (compatible; deep-research-demo/0.1)"
MAX_DOWNLOAD_BYTES = 2_000_000
MAX_RESULTS = 5

_SSL_CTX = ssl.create_default_context(cafile=certifi.where())


# ------------------------------------------------------------------ search

def _clean_ddg_url(href: str) -> str:
    """DDG result links are often redirects (/l/?uddg=<encoded-real-url>)."""
    if "duckduckgo.com/l/" in href or href.startswith("/l/"):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        real = params.get("uddg", [""])[0]
        if real:
            return real
    if href.startswith("//"):
        return "https:" + href
    return href


class _DDGResultParser(HTMLParser):
    """Tolerant parser for BOTH DDG result flavors:
    html.duckduckgo.com (`result__a`/`result__snippet`) and
    lite.duckduckgo.com (`result-link` anchor / `result-snippet` td)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hits: list[SearchHit] = []
        self._current: dict | None = None
        self._in_title = False
        self._snippet_tag: str | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        cls = a.get("class", "")
        if tag == "a" and ("result__a" in cls or "result-link" in cls):
            self._flush()
            self._current = {"url": _clean_ddg_url(a.get("href", "")), "title": "", "snippet": ""}
            self._in_title = True
        elif ("result__snippet" in cls or "result-snippet" in cls) and self._current is not None:
            self._snippet_tag = tag

    def handle_endtag(self, tag):
        if self._in_title and tag == "a":
            self._in_title = False
        elif self._snippet_tag is not None and tag == self._snippet_tag:
            self._snippet_tag = None
            self._flush()

    def handle_data(self, data):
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


def parse_ddg_html(html: str, max_results: int = MAX_RESULTS) -> list[SearchHit]:
    parser = _DDGResultParser()
    parser.feed(html)
    parser.close()
    return parser.hits[:max_results]


class DuckDuckGoSearchProvider:
    ENDPOINT = "https://lite.duckduckgo.com/lite/"

    def __init__(self, timeout: float = 20.0, endpoint: str | None = None) -> None:
        self.timeout = timeout
        self.endpoint = endpoint or self.ENDPOINT

    def search(self, query: str) -> list[SearchHit]:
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
        return parse_ddg_html(html)


def parse_gnews_rss(xml_text: str, max_results: int = MAX_RESULTS) -> list[SearchHit]:
    root = ET.fromstring(xml_text)
    hits: list[SearchHit] = []
    for item in root.iter("item"):
        url = (item.findtext("link") or "").strip()
        if not url:
            continue
        title = " ".join((item.findtext("title") or "").split())
        snippet = " ".join(html_to_text(item.findtext("description") or "").split())
        hits.append(SearchHit(url=url, title=title, snippet=snippet[:400]))
        if len(hits) >= max_results:
            break
    return hits


class GoogleNewsRSSProvider:
    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def search(self, query: str) -> list[SearchHit]:
        q = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CTX) as resp:
            xml_text = resp.read(MAX_DOWNLOAD_BYTES).decode("utf-8", errors="replace")
        return parse_gnews_rss(xml_text)


class LadderSearchProvider:
    """Empty OR exploded primary -> fallback; both dead -> honest empty list."""

    def __init__(self, primary, fallback) -> None:
        self.primary = primary
        self.fallback = fallback

    def search(self, query: str) -> list[SearchHit]:
        try:
            hits = self.primary.search(query)
        except Exception as exc:
            logger.warning("primary search failed (%s); using fallback", type(exc).__name__)
            hits = []
        if hits:
            return hits
        return self.fallback.search(query)


# ------------------------------------------------------------------- fetch

_SKIP_CONTENT = frozenset({"script", "style", "noscript", "template", "head", "svg"})
_BLOCK_TAGS = frozenset(
    {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_CONTENT:
            self._skip_depth += 1
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_CONTENT and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in _BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data):
        if self._skip_depth == 0 and data.strip():
            self._chunks.append(data)


def html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    text = "".join(extractor._chunks)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class UrllibFetchProvider:
    """GET a page and return readable text. No JS rendering — honest limit."""

    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def fetch(self, url: str) -> str:
        scheme = urllib.parse.urlparse(url).scheme.lower()
        if scheme not in ("http", "https"):
            raise ValueError(f"refusing non-http(s) scheme: {scheme or '<none>'}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=self.timeout, context=_SSL_CTX) as resp:
            raw = resp.read(MAX_DOWNLOAD_BYTES)
        return html_to_text(raw.decode("utf-8", errors="replace"))


def make_default_search() -> LadderSearchProvider:
    return LadderSearchProvider(DuckDuckGoSearchProvider(), GoogleNewsRSSProvider())


def make_default_fetch() -> UrllibFetchProvider:
    return UrllibFetchProvider()
