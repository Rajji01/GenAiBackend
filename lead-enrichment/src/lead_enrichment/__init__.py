"""Sales & lead enrichment pipeline - free-tier rebuild of the Oxylabs demo.

Reference: freeCodeCamp "AI Agents for Beginners" sales-lead-enrichment agent
(search + scrape + LLM scoring). This rebuild replaces every paid dependency:

  Oxylabs /v1/search  -> DuckDuckGo HTML endpoint (keyless, free)
  Oxylabs /v1/scrape  -> urllib fetch + stdlib HTML-to-text (no JS rendering)
  OpenAI GPT-4.1      -> free-tier Gemini structured output
  Google Sheets       -> a local CSV (same columns as the reference sheet)

And it replaces the reference's prompt-begged budget ("call each tool EXACTLY
ONCE") with a deterministic pipeline where the budget is CODE: one search,
one fetch, one LLM call per lead - extra spend is structurally impossible.
"""
