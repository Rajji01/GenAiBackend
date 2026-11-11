"""
Suite-wide bootstrap, imported by pytest before any test module.

The suite's contract (README "Test" section) is: no network, no real API
key. But config.Settings requires gemini_api_key, and db.py builds its
engine via get_settings() at import time — so on a machine without a
.env file (fresh clone, CI), collection itself died with a pydantic
ValidationError before any mock or fixture could run. On the original
dev machine a real .env masked this completely.

A placeholder key here keeps the no-key contract actually true on a
clean checkout. Nothing in the suite ever sends it anywhere: the LLM
and embedding boundaries are mocked in every test that reaches them.
setdefault (not assignment) so a developer's real environment, if
present, is left untouched.
"""

import os

os.environ.setdefault("GEMINI_API_KEY", "test-key-never-sent-anywhere")

# The suite mocks the embedding boundary with CONSTANT vectors, so two
# completely different narrations look identical (cosine 1.0) to the
# semantic cache — six unrelated tests false-hit it the first time the
# full suite ran after the cache landed (2026-11-12). Default the cache
# OFF for the suite via its ops kill-switch; tests/test_semantic_cache.py
# re-enables it explicitly (it controls its own vectors).
os.environ.setdefault("SEMANTIC_CACHE_ENABLED", "false")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_llm_breaker():
    """Hardening H2: the circuit breaker is process-wide shared state
    (by design — one upstream, one breaker). Without this reset, a
    test that drives five provider failures would open the circuit
    for every LATER test in the run, making the suite order-dependent
    — the test-suite version of the exact blast-radius problem the
    breaker exists to contain."""
    from narration_enrichment.circuit_breaker import _reset_for_tests

    _reset_for_tests()

    # Same reasoning for H4's in-flight counter: shared process state
    # must never leak capacity (or the lack of it) across tests.
    from narration_enrichment.load_shed import _reset_for_tests as _reset_shed

    _reset_shed()

    # Semantic cache keeps in-process hit/miss counters — same shared-state
    # reasoning: reset so a test asserting a hit-rate isn't polluted by earlier
    # tests' /enrich calls.
    from narration_enrichment.semantic_cache import reset_stats as _reset_cache

    _reset_cache()

    # Walk 8: the per-key MCP token buckets are process-wide too — a test
    # that drains a key's budget must not rate-limit a later test's calls.
    from narration_enrichment.token_bucket import _reset_for_tests as _reset_bucket

    _reset_bucket()
    yield
