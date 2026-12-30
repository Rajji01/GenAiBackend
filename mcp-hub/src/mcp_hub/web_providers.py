"""Keyless web search ladder — the hub's EXTERNAL system (P-III decision #3).

Deliberate per-project COPY of the proven lead-enrichment/deep-research stack
(house no-shared-libs rule): DDG lite POST -> Google News RSS; empty OR error
walks down the ladder (challenge pages parse to 0 hits, so empty counts).
certifi TLS on every urlopen — verification is never turned off."""

from __future__ import annotations

import logging
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import certifi

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (compatible; mcp-hub-demo/0.1)"
MAX_RESULTS = 5
TIMEOUT_SECONDS = 15.0
_SSL_CTX = ssl.create_default_context(cafile=certifi.where())


def _http(url: str, data: bytes | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS, context=_SSL_CTX) as resp:
        return resp.read(2_000_000).decode("utf-8", errors="replace")


def _clean_ddg_url(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = urllib.parse.parse_qs(parsed.query)
        if "uddg" in qs:
            return qs["uddg"][0]
    return href


class _DDGParser(HTMLParser):
    """lite.duckduckgo markup: result links + snippets in table rows."""

    def __init__(self) -> None:
        super().__init__()
        self.hits: list[dict] = []
        self._href: str | None = None
        self._title: list[str] = []
        self._snippet: list[str] = []
        self._mode = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "")
        if tag == "a" and ("result-link" in cls or "result__a" in cls):
            self._flush()
            self._href = _clean_ddg_url(a.get("href", ""))
            self._mode = "title"
        elif tag == "td" and "result-snippet" in cls:
            self._mode = "snippet"

    def handle_endtag(self, tag):
        if tag == "a" and self._mode == "title":
            self._mode = ""
        elif tag == "td" and self._mode == "snippet":
            self._mode = ""

    def handle_data(self, data):
        if self._mode == "title":
            self._title.append(data)
        elif self._mode == "snippet":
            self._snippet.append(data)

    def _flush(self):
        if self._href:
            self.hits.append({
                "title": " ".join("".join(self._title).split()),
                "url": self._href,
                "snippet": " ".join("".join(self._snippet).split())[:400],
            })
        self._href, self._title, self._snippet = None, [], []

    def close(self):
        super().close()
        self._flush()


def parse_ddg_html(html: str) -> list[dict]:
    p = _DDGParser()
    p.feed(html)
    p.close()
    return p.hits[:MAX_RESULTS]


def parse_gnews_rss(xml_text: str) -> list[dict]:
    hits: list[dict] = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        if not link:
            continue
        hits.append({
            "title": (item.findtext("title") or "").strip(),
            "url": link,
            "snippet": " ".join((item.findtext("description") or "").split())[:400],
        })
        if len(hits) >= MAX_RESULTS:
            break
    return hits


class LadderWebSearch:
    """DDG lite -> Google News RSS. Error OR empty descends; both empty = []."""

    def __init__(self, http=_http) -> None:
        self._http = http

    def _ddg(self, query: str) -> list[dict]:
        body = urllib.parse.urlencode({"q": query}).encode("utf-8")
        return parse_ddg_html(self._http("https://lite.duckduckgo.com/lite/", body))

    def _gnews(self, query: str) -> list[dict]:
        q = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
        return parse_gnews_rss(self._http(url))

    def search(self, query: str) -> list[dict]:
        for name, fn in (("ddg", self._ddg), ("gnews", self._gnews)):
            try:
                hits = fn(query)
            except Exception as exc:
                logger.warning("web_search rung %s failed: %s", name, type(exc).__name__)
                continue
            if hits:
                return hits
        return []
