"""The Gemini leg - the only paid-ish piece, and it's the FREE tier.

Replaces the reference's OpenAI GPT-4.1 client. google-genai's structured
output (response_schema = the Pydantic model) plays the role Instructor plays
on the narration platform: the reply is parsed AND validated at the boundary.

Imported lazily by the CLI so the test suite (and any fixture-only run)
never needs the package configured or a key present.
"""

from __future__ import annotations

import os

from .schemas import LeadEnrichment

DEFAULT_MODEL = "gemini-2.5-flash"


def make_gemini_llm(model: str | None = None):
    """Build the LLM callable. Requires GEMINI_API_KEY in the environment."""
    from google import genai  # lazy: only the live path pays this import

    client = genai.Client()  # reads GEMINI_API_KEY
    model_name = model or os.environ.get("LEAD_ENRICHMENT_MODEL", DEFAULT_MODEL)

    def llm(prompt: str) -> LeadEnrichment:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": LeadEnrichment,
            },
        )
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, LeadEnrichment):
            return parsed
        # Fall back to validating the raw text - never trust, always validate.
        return LeadEnrichment.model_validate_json(response.text)

    return llm
