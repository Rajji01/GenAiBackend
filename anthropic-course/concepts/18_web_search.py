"""
Lesson 18 — Web search — GEMINI port: google_search GROUNDING.
Explainer: 18_web_search.md §5. Pairs with 18_web_search_claude.py.

Unlike the text editor (L17 — no Gemini equivalent), web search HAS a
direct twin: the google_search grounding tool. Search runs server-side
there too, and the response carries grounding_metadata:
  - web_search_queries   = what was searched (Claude: server_tool_use)
  - grounding_chunks     = the sources (uri, title)
  - grounding_supports   = which answer segments which chunk supports
                           (Claude: citations on text blocks)
Differences worth saying: no max_uses cap and no allowed_domains filter
on the Gemini side — Anthropic's budget/domain controls are richer.

Costs live Gemini quota — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/18_web_search.py
"""

from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = genai.Client()
MODEL = "gemini-2.0-flash"

CONFIG = types.GenerateContentConfig(
    tools=[types.Tool(google_search=types.GoogleSearch())])


if __name__ == "__main__":
    response = client.models.generate_content(
        model=MODEL,
        contents=("What did Anthropic announce most recently? "
                  "One short paragraph."),
        config=CONFIG,
    )

    print("=== answer ===")
    print(response.text)

    meta = response.candidates[0].grounding_metadata
    if meta is None:
        print("\n(no grounding metadata — the model answered without searching)")
    else:
        print("\n=== what was searched (server_tool_use ka twin) ===")
        for q in (meta.web_search_queries or []):
            print(f"  [searched: {q!r}]")

        print("\n=== sources (grounding_chunks) ===")
        chunks = meta.grounding_chunks or []
        for chunk in chunks[:8]:
            web = getattr(chunk, "web", None)
            if web:
                print(f"  • {web.title} — {web.uri}")

        print("\n=== citations (grounding_supports → which text, which source) ===")
        for support in (meta.grounding_supports or [])[:6]:
            seg = getattr(support.segment, "text", "")[:70]
            idxs = list(support.grounding_chunk_indices or [])
            print(f"  \"{seg}...\"  <- chunks {idxs}")

    print("\nTakeaway: same server-side search + grounding shape; Anthropic adds "
          "max_uses + allowed_domains (budget & domain control), Gemini does not.")
