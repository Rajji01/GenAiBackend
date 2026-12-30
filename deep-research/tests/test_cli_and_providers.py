import json

import pytest
from sqlalchemy.orm import Session

from deep_research.cli import main
from deep_research.db import Report, create_run, get_engine, save_source, session_scope
from deep_research.live_providers import (
    LadderSearchProvider,
    UrllibFetchProvider,
    _clean_ddg_url,
    html_to_text,
    parse_ddg_html,
    parse_gnews_rss,
)
from deep_research.tools import SearchHit


LITE_HTML = """
<table>
  <tr><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Freal.example%2Fpage" class='result-link'>Real Page</a></td></tr>
  <tr><td class='result-snippet'>The <b>real</b> snippet text.</td></tr>
  <tr><td><a rel="nofollow" href="https://plain.example/x" class='result-link'>Plain Link</a></td></tr>
</table>
"""

GNEWS_XML = """<?xml version="1.0"?>
<rss><channel>
  <item><title>Big News</title><link>https://news.example/a</link><description>&lt;p&gt;Body &lt;b&gt;here&lt;/b&gt;&lt;/p&gt;</description></item>
  <item><title>No Link</title><link></link><description>skipped</description></item>
</channel></rss>
"""


def test_lite_markup_parses_and_redirect_decodes():
    hits = parse_ddg_html(LITE_HTML)
    assert hits[0].url == "https://real.example/page"
    assert hits[0].title == "Real Page"
    assert "real snippet" in hits[0].snippet
    assert hits[1].url == "https://plain.example/x"  # trailing snippet-less result flushed


def test_clean_ddg_url_passthrough():
    assert _clean_ddg_url("https://x.example/a") == "https://x.example/a"
    assert _clean_ddg_url("//cdn.example/a") == "https://cdn.example/a"


def test_gnews_rss_parses_and_skips_linkless():
    hits = parse_gnews_rss(GNEWS_XML)
    assert len(hits) == 1
    assert hits[0].url == "https://news.example/a"
    assert hits[0].snippet == "Body here"


def test_ladder_falls_on_empty_and_error():
    class Boom:
        def search(self, q):
            raise RuntimeError("down")

    class Empty:
        def search(self, q):
            return []

    class Canned:
        def __init__(self):
            self.calls = 0

        def search(self, q):
            self.calls += 1
            return [SearchHit(url="https://f.example", title="t", snippet="")]

    fb = Canned()
    assert LadderSearchProvider(Boom(), fb).search("q")[0].url == "https://f.example"
    assert LadderSearchProvider(Empty(), fb).search("q")[0].url == "https://f.example"
    # primary wins -> fallback untouched
    fb2 = Canned()
    primary = Canned()
    LadderSearchProvider(primary, fb2).search("q")
    assert primary.calls == 1 and fb2.calls == 0


def test_fetch_refuses_non_http_before_any_socket():
    with pytest.raises(ValueError):
        UrllibFetchProvider().fetch("file:///etc/passwd")


def test_html_to_text_strips_script_and_style():
    text = html_to_text("<head><title>t</title></head><p>keep</p><script>drop()</script><style>.x{}</style><p>also</p>")
    assert "keep" in text and "also" in text
    assert "drop" not in text and ".x" not in text


def _seeded_db(tmp_path):
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    engine = get_engine(url)
    with session_scope(engine) as s:
        run = create_run(s, "why did X happen?", 10, 5)
        src, _ = save_source(s, run.id, "https://a.example/x", "because of Y", title="X report")
        s.add(
            Report(
                run_id=run.id,
                draft_json="{}",
                verified_json=json.dumps(
                    {
                        "summary": "X happened because of Y.",
                        "claims": [
                            {"text": "X because Y", "citations": [{"source_id": src.id, "quote": "because of Y"}], "unverified": False}
                        ],
                        "dropped_citations": 0,
                    }
                ),
                critic_json=json.dumps(
                    {"verdicts": [], "conflicts": [], "dropped_conflicts": 0, "conflict_scan": "done"}
                ),
            )
        )
        return url, run.id


def test_cli_show_is_free_and_prints_the_trail(tmp_path, capsys):
    url, run_id = _seeded_db(tmp_path)
    assert main(["--db", url, "show", str(run_id)]) == 0
    out = capsys.readouterr().out
    assert "why did X happen?" in out
    assert "[source" in out and "because of Y" in out
    assert "conflict scan: done" in out


def test_cli_list_and_missing_run(tmp_path, capsys):
    url, run_id = _seeded_db(tmp_path)
    assert main(["--db", url, "list"]) == 0
    assert "why did X happen?" in capsys.readouterr().out
    assert main(["--db", url, "show", str(run_id + 99)]) == 1
