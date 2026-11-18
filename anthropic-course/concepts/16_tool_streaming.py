"""
Lesson 16 — Tool streaming — GEMINI port (the honest-difference edition).
Explainer: 16_tool_streaming.md §5. Pairs with 16_tool_streaming_claude.py.

The one-line truth: Gemini's generate_content_stream streams TEXT in
chunks, but a function_call part arrives WHOLE in one chunk — there is no
partial-args / input_json equivalent and no eager-vs-buffered knob. So the
"watch the arguments being typed" UX from the Claude twin cannot be built
here; what CAN be built is: stream the text, receive the complete
function_call, run it, continue. This file demonstrates exactly that and
prints where the function_call lands mid-stream — the difference IS the
lesson (arg-granularity is provider-specific; design portable systems
around progress events, like walk-42's SSE, not around arg streaming).

Costs live Gemini quota (1-2 calls, free tier fine) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/16_tool_streaming.py
"""

from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = genai.Client()
MODEL = "gemini-2.0-flash"


def save_article(abstract, meta=None):
    print(f"\n[FAKE save_article] abstract={abstract[:60]}... meta={meta}")
    return "saved"


DECLARATION = types.FunctionDeclaration(
    name="save_article",
    description=("Saves a short article. Use it to store the article the user asked you "
                 "to write; abstract = 3-4 sentences, meta.review = one editorial sentence."),
    parameters={
        "type": "object",
        "properties": {
            "abstract": {"type": "string", "description": "3-4 sentence abstract."},
            "meta": {"type": "object", "properties": {
                "word_count": {"type": "number"},
                "review": {"type": "string"}}},
        },
        "required": ["abstract"],
    },
)

CONFIG = types.GenerateContentConfig(tools=[types.Tool(function_declarations=[DECLARATION])])

PROMPT = ("Write a 4-sentence abstract about why idempotent consumers make at-least-once "
          "delivery safe, then save it with the save_article tool, including "
          "meta.word_count and meta.review.")


if __name__ == "__main__":
    print("=== Gemini streaming with a tool (function_call arrives WHOLE) ===")
    chunks = 0
    calls = []
    for chunk in client.models.generate_content_stream(
        model=MODEL, contents=PROMPT, config=CONFIG
    ):
        chunks += 1
        for cand in (chunk.candidates or []):
            for part in (cand.content.parts or []):
                if getattr(part, "text", None):
                    print(part.text, end="", flush=True)
                call = getattr(part, "function_call", None)
                if call:
                    # No partial_json / snapshot here: args land complete,
                    # already a dict — nothing to accumulate or guard-parse.
                    calls.append(call)
                    print(f"\n[chunk #{chunks}] function_call arrived WHOLE: "
                          f"{call.name}(keys={list(dict(call.args))})")

    print(f"\n--- done: {chunks} chunks, {len(calls)} function_call(s) ---")
    for call in calls:
        save_article(**dict(call.args))
    print("\nTakeaway: text streamed chunk-by-chunk; the tool args did NOT — "
          "arg-level streaming is Anthropic-specific granularity (Claude twin, demo B).")
