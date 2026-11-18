"""
Lesson 18 — The web search tool (CLAUDE native, server tool).
Explainer: 18_web_search.md. Pairs with 18_web_search.py (Gemini grounding).

SERVER tool = no handler, no tool_result, no loop: Claude searches on
Anthropic's infra and the multi-block answer arrives in ONE response.
Our whole job is PARSING it — including the course-skipped pitfall:
web_search_tool_result.content is a LIST on success but an ERROR OBJECT
on failure (max_uses_exceeded etc.), with HTTP 200 and no exception.

PREREQ: Web Search must be ENABLED in the org console
(console.anthropic.com -> settings -> privacy) or the request errors.
Costs live quota + per-search billing — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/18_web_search_claude.py
"""

from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = Anthropic()
MODEL = "claude-haiku-4-5"

# web_search_20250305 is the right variant FOR THIS MODEL (haiku-4-5);
# 4.6+/5.x models take the newer web_search_20260209 (dynamic filtering).
WEB_SEARCH = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 3,   # the cost guard: follow-up searches are Claude's call, billed per search
}


def render(response) -> None:
    """Walk the block zoo the way a UI would: sources up top, citations inline."""
    sources: list[tuple[str, str]] = []
    print(f"[stop_reason={response.stop_reason}]")
    for block in response.content:
        btype = getattr(block, "type", "?")

        if btype == "server_tool_use":
            # Transparency: the EXACT query Claude sent.
            print(f"\n  [searched: {block.input.get('query')!r}]")

        elif btype == "web_search_tool_result":
            content = block.content
            # THE pitfall: success content is a LIST, an error is an OBJECT —
            # branch on shape before indexing (no exception is raised!).
            if isinstance(content, list):
                for result in content:
                    sources.append((getattr(result, "title", "?"),
                                    getattr(result, "url", "?")))
            else:
                print(f"  [search tool ERROR: {getattr(content, 'error_code', content)}]")

        elif btype == "text":
            print(block.text, end="")
            for cite in (getattr(block, "citations", None) or []):
                print(f"\n    [cite: {getattr(cite, 'title', '?')} — "
                      f"{getattr(cite, 'url', '?')}\n"
                      f"     \"{(getattr(cite, 'cited_text', '') or '')[:90]}...\"]")

    print("\n\n--- sources found ---")
    for title, url in sources[:8]:
        print(f"  • {title} — {url}")


if __name__ == "__main__":
    print("=== 1) open web search (max_uses=3) ===")
    render(client.messages.create(
        model=MODEL, max_tokens=1500,
        messages=[{"role": "user", "content":
                   "What did Anthropic announce most recently? One short paragraph, cite sources."}],
        tools=[WEB_SEARCH],
    ))

    print("\n\n=== 2) domain-restricted (allowed_domains — the grounding-quality lever) ===")
    render(client.messages.create(
        model=MODEL, max_tokens=1500,
        messages=[{"role": "user", "content":
                   "What does recent research say about how much weekly exercise adults "
                   "need? Two sentences, cite sources."}],
        tools=[{**WEB_SEARCH, "allowed_domains": ["nih.gov"]}],  # never WITH blocked_domains
    ))
