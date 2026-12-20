"""Providers: DDG parsing, redirect decoding, html-to-text, scheme guard.

All zero-network: the DDG parser is fed canned HTML; the fetch provider's
scheme guard fires BEFORE any socket is opened.
"""

import pytest

from lead_enrichment.providers import (
    FixtureFetchProvider,
    FixtureSearchProvider,
    LadderSearchProvider,
    SearchHit,
    UrllibFetchProvider,
    _clean_ddg_url,
    html_to_text,
    parse_ddg_html,
    parse_gnews_rss,
)

DDG_HTML = """
<html><body>
<div class="result">
  <h2 class="result__title">
    <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Flinear.app%2Fnews&rut=abc">Linear <b>News</b></a>
  </h2>
  <a class="result__snippet" href="#">Linear launched <b>new</b> automation   features.</a>
</div>
<div class="result">
  <h2 class="result__title"><a class="result__a" href="https://example.com/post">Plain link</a></h2>
  <a class="result__snippet" href="#">A second snippet.</a>
</div>
<div class="result">
  <h2 class="result__title"><a class="result__a" href="https://nosnippet.example.com">No snippet result</a></h2>
</div>
</body></html>
"""


def test_parser_extracts_titles_urls_snippets():
    hits = parse_ddg_html(DDG_HTML)
    assert len(hits) == 3
    # redirect decoded to the real URL
    assert hits[0].url == "https://linear.app/news"
    # nested <b> inside title/snippet does not break collection
    assert hits[0].title == "Linear News"
    assert hits[0].snippet == "Linear launched new automation features."
    assert hits[1].url == "https://example.com/post"
    # a snippet-less trailing result still flushes
    assert hits[2].url == "https://nosnippet.example.com"
    assert hits[2].snippet == ""


def test_parser_respects_max_results():
    assert len(parse_ddg_html(DDG_HTML, max_results=1)) == 1


def test_clean_ddg_url_passthrough_and_protocol_relative():
    assert _clean_ddg_url("https://a.com/x") == "https://a.com/x"
    assert _clean_ddg_url("//cdn.example.com/y") == "https://cdn.example.com/y"


def test_html_to_text_strips_scripts_and_splits_blocks():
    html = (
        "<html><head><title>T</title><style>.x{}</style></head><body>"
        "<script>alert('evil')</script><p>Hello   world</p><p>Second</p>"
        "<noscript>enable js</noscript></body></html>"
    )
    text = html_to_text(html)
    assert "alert" not in text and "enable js" not in text and ".x{}" not in text
    assert "Hello world" in text
    assert text.index("Hello world") < text.index("Second")


def test_fetch_refuses_non_http_schemes_without_network():
    provider = UrllibFetchProvider()
    with pytest.raises(ValueError):
        provider.fetch("file:///etc/passwd")
    with pytest.raises(ValueError):
        provider.fetch("not-a-url")


LITE_HTML = """
<table>
<tr><td>1.&nbsp;</td><td>
  <a rel="nofollow" href="https://supabase.com/blog" class='result-link'>Supabase Blog: the Postgres platform</a>
</td></tr>
<tr><td>&nbsp;</td><td class='result-snippet'>
  Get all your <b>Supabase</b> News on the blog.
</td></tr>
</table>
"""


def test_parser_handles_lite_markup_too():
    hits = parse_ddg_html(LITE_HTML)
    assert len(hits) == 1
    assert hits[0].url == "https://supabase.com/blog"
    assert hits[0].title == "Supabase Blog: the Postgres platform"
    assert hits[0].snippet == "Get all your Supabase News on the blog."


GNEWS_XML = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>q - Google News</title>
<item><title>Supabase raises  round</title><link>https://news.google.com/rss/articles/abc</link>
<description>&lt;a href="x"&gt;Supabase raises&lt;/a&gt; a &lt;b&gt;big&lt;/b&gt; round</description></item>
<item><title>Second</title><link>https://news.google.com/rss/articles/def</link></item>
<item><title>no link, skipped</title><link></link></item>
</channel></rss>
"""


def test_gnews_rss_parser_extracts_and_strips_html():
    hits = parse_gnews_rss(GNEWS_XML)
    assert len(hits) == 2
    assert hits[0].url == "https://news.google.com/rss/articles/abc"
    assert hits[0].title == "Supabase raises round"
    assert hits[0].snippet == "Supabase raises a big round"
    assert parse_gnews_rss(GNEWS_XML, max_results=1)[0].title == "Supabase raises round"


class _Boom:
    def search(self, query, max_results=5):
        raise RuntimeError("blocked")


class _Counting:
    def __init__(self, hits):
        self.hits, self.calls = hits, 0

    def search(self, query, max_results=5):
        self.calls += 1
        return self.hits


def test_ladder_primary_wins_fallback_untouched():
    hit = [SearchHit("https://a.com", "A", "s")]
    fallback = _Counting([SearchHit("https://b.com", "B", "s")])
    ladder = LadderSearchProvider(_Counting(hit), fallback)
    assert ladder.search("q")[0].url == "https://a.com"
    assert fallback.calls == 0


def test_ladder_falls_on_empty_and_on_exception():
    hit = [SearchHit("https://b.com", "B", "s")]
    assert LadderSearchProvider(_Counting([]), _Counting(hit)).search("q")[0].url == "https://b.com"
    assert LadderSearchProvider(_Boom(), _Counting(hit)).search("q")[0].url == "https://b.com"


def test_ladder_both_dead_returns_honest_empty():
    assert LadderSearchProvider(_Boom(), _Counting([])).search("q") == []


def test_fixture_providers_contract():
    search = FixtureSearchProvider({"q": [SearchHit("https://a.com", "A", "s")]})
    assert search.search("q")[0].url == "https://a.com"
    assert search.search("unknown") == []  # honest empty, not an error
    fetch = FixtureFetchProvider({"https://a.com": "text"})
    assert fetch.fetch("https://a.com") == "text"
    with pytest.raises(KeyError):  # unknown url = provider failure
        fetch.fetch("https://b.com")
