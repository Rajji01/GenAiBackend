"""P3: web ladder parsers (canned, zero network) + LiveEvalOps over a real
in-memory EvalOps DB (library import — still zero network)."""

from mcp_hub.web_providers import LadderWebSearch, parse_ddg_html, parse_gnews_rss

LITE_HTML = """
<table><tr><td><a class="result-link" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fspec">MCP spec</a></td></tr>
<tr><td class="result-snippet"> The 2026-07-28  revision… </td></tr>
<tr><td><a class="result-link" href="https://example.org/plain">Plain hit</a></td></tr></table>
"""

GNEWS_XML = """<rss><channel>
<item><title>Hub news</title><link>https://news.example.com/a</link><description>alpha &amp; beta</description></item>
<item><title>No link item</title><link></link></item>
<item><title>Second</title><link>https://news.example.com/b</link></item>
</channel></rss>"""


def test_ddg_parse_decodes_redirect_and_flushes_trailing():
    hits = parse_ddg_html(LITE_HTML)
    assert [h["url"] for h in hits] == ["https://example.com/spec", "https://example.org/plain"]
    assert hits[0]["snippet"].startswith("The 2026-07-28")


def test_gnews_parse_skips_linkless():
    hits = parse_gnews_rss(GNEWS_XML)
    assert [h["url"] for h in hits] == ["https://news.example.com/a", "https://news.example.com/b"]


def test_ladder_falls_on_error_and_empty():
    calls = []

    def http(url, data=None):
        calls.append(url)
        if "duckduckgo" in url:
            raise ConnectionError("blocked")
        return GNEWS_XML

    hits = LadderWebSearch(http=http).search("mcp")
    assert len(hits) == 2 and len(calls) == 2  # ddg failed -> gnews answered

    def http_empty(url, data=None):
        return "<table></table>" if "duckduckgo" in url else GNEWS_XML

    assert LadderWebSearch(http=http_empty).search("mcp")[0]["title"] == "Hub news"


def test_ladder_primary_win_skips_fallback():
    calls = []

    def http(url, data=None):
        calls.append(url)
        return LITE_HTML

    assert len(LadderWebSearch(http=http).search("mcp")) == 2
    assert len(calls) == 1  # gnews never contacted


def test_live_evalops_reads_runs_via_library(monkeypatch):
    """The path-dep payoff: hub never hand-writes evalops table names."""
    import json

    from evalops.db import Dataset, Run, get_engine
    from sqlalchemy.orm import Session

    from mcp_hub.live_backends import LiveEvalOps

    url = "sqlite:///:memory:"
    engine = get_engine(url)
    with Session(engine) as s:
        d = Dataset(name="pii", version=1, checksum="abc")
        s.add(d)
        s.flush()
        s.add(Run(dataset_id=d.id, task_name="t.py:fn", scorers_json="[]",
                  summary_json=json.dumps({"pass_rate": 1.0})))
        s.commit()

    # LiveEvalOps re-opens by URL; :memory: would be a NEW empty db, so use the
    # same engine via monkeypatching get_engine — the query path is what's tested.
    import mcp_hub.live_backends as lb

    monkeypatch.setattr("evalops.db.get_engine", lambda u=None: engine)
    rows = LiveEvalOps(url).history(5)
    assert rows == [{
        "run_id": 1, "dataset": "pii", "task": "t.py:fn",
        "started_at": rows[0]["started_at"], "finished_at": None,
        "summary": {"pass_rate": 1.0},
    }]
