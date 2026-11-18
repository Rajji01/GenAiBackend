"""
Lesson 16 — Tool streaming + eager input streaming (CLAUDE native).
Explainer: 16_tool_streaming.md. Pairs with 16_tool_streaming.py (Gemini).

Demo A — DEFAULT: client.messages.stream() + a tool whose args are long.
  Watch input_json events arrive in BURSTS (the API buffers until each
  top-level key-value pair is complete and schema-valid, then flushes).
Demo B — EAGER (the course called it fine-grained): the SAME tool with
  eager_input_streaming: true ON THE TOOL DEFINITION (current API — no
  beta header, no client.beta.*; the 2025 beta header is legacy).
  Chunks arrive as generated; validation is OFF, so every parse is
  guarded and stop_reason is checked before "running" the tool.

Costs live Anthropic quota (2 calls) — run when YOU choose (§3-6):
    C:/Users/prern/AppData/Local/Programs/Python/Python313/python.exe anthropic-course/concepts/16_tool_streaming_claude.py
"""

import json
from pathlib import Path

from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv(Path(__file__).resolve().parents[2] / "narration-enrichment" / ".env")

client = Anthropic()
MODEL = "claude-haiku-4-5"

# A "tool-as-document-writer" — args are long enough that streaming them
# matters (the course's save_article shape: one long top-level string +
# a nested meta object, so the per-top-level-key buffering is VISIBLE).
SAVE_ARTICLE = {
    "name": "save_article",
    "description": ("Saves a short article. Use it to store the article the user asked "
                    "you to write. The abstract should be 3-4 sentences; meta.review is "
                    "a one-sentence editorial note."),
    "input_schema": {
        "type": "object",
        "properties": {
            "abstract": {"type": "string", "description": "3-4 sentence article abstract."},
            "meta": {
                "type": "object",
                "properties": {
                    "word_count": {"type": "number", "description": "Approximate word count."},
                    "review": {"type": "string", "description": "One-sentence editorial note."},
                },
            },
        },
        "required": ["abstract"],
    },
}

PROMPT = ("Write a 4-sentence abstract about why idempotent consumers make "
          "at-least-once delivery safe, then save it with the save_article tool, "
          "including meta.word_count and meta.review.")


def demo(label: str, tools: list) -> None:
    print(f"\n=== {label} ===")
    events = 0
    with client.messages.stream(
        model=MODEL, max_tokens=1000,
        messages=[{"role": "user", "content": PROMPT}],
        tools=tools,
    ) as stream:
        for event in stream:
            if event.type == "text":
                print(event.text, end="", flush=True)
            elif event.type == "input_json":
                events += 1
                # partial_json = this chunk; snapshot = cumulative so far.
                print(f"\n[input_json #{events}] partial={event.partial_json!r}")
                try:
                    parsed = json.loads(event.snapshot) if event.snapshot else {}
                    keys = list(parsed) if isinstance(parsed, dict) else type(parsed).__name__
                    print(f"             snapshot parses OK, top-level keys so far: {keys}")
                except json.JSONDecodeError:
                    # EXPECTED in eager mode mid-stream (and possible on junk):
                    # incomplete JSON until more chunks land. Never crash on it.
                    print("             snapshot not parseable yet (expected mid-stream in eager mode)")
        final = stream.get_final_message()

    print(f"\n--- done: {events} input_json events, stop_reason={final.stop_reason} ---")
    # The L14/16 discipline: before EXECUTING the tool, check how the turn
    # ended — on max_tokens the input may be TRUNCATED (eager mode won't
    # have validated it for you), and the final parse must be guarded too.
    if final.stop_reason == "tool_use":
        block = next(b for b in final.content if b.type == "tool_use")
        print(f"final tool input keys: {list(block.input)}")
    else:
        print("turn did not end in tool_use — nothing to execute")


if __name__ == "__main__":
    # A) default: buffered + validated -> delay-then-burst per top-level key
    demo("A) DEFAULT (buffered + validated: bursts per top-level key)", [SAVE_ARTICLE])

    # B) eager: same tool + eager_input_streaming on the TOOL (current API —
    # no beta header; the course-era fine-grained beta header is legacy).
    eager_tool = {**SAVE_ARTICLE, "eager_input_streaming": True}
    demo("B) EAGER (chunks as generated; validation OFF -> guard every parse)", [eager_tool])
