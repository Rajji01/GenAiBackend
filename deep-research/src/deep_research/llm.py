"""Free Gemini LLM seam — the only module that touches a provider SDK.

Every stage (planner / executor / synthesizer / critic) takes a plain
`llm(prompt) -> str` callable, so this module is swappable config, not
architecture (the EvalOps judge-seam rule). google-genai is imported LAZILY:
tests and all zero-network paths never pay the import.

Replies are requested as JSON (`response_mime_type`) because every stage's
prompt demands a JSON object — but the stages still parse-and-validate
everything themselves: never trust, always validate.
"""

from __future__ import annotations

import os

DEFAULT_MODEL = "gemini-2.5-flash"


def make_gemini_llm(model: str | None = None):
    """Build the live callable. Needs GEMINI_API_KEY in the env (free tier
    ~5 req/min — one research run fits the default budgets)."""
    from google import genai  # lazy: only the live path pays this

    client = genai.Client()  # reads GEMINI_API_KEY
    chosen = model or os.environ.get("RESEARCH_MODEL") or DEFAULT_MODEL

    def llm(prompt: str) -> str:
        response = client.models.generate_content(
            model=chosen,
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        return response.text or ""

    return llm
