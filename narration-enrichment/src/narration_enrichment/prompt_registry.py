"""
Walk 40 — prompt versioning: prompts are deployable artifacts.

Walk 39's shadow covers the MODEL changing under a customer. The other
silent-regression source is the PROMPT: edit one line of a template and
the output distribution shifts while every test stays green (CI mocks
the LLM) and nothing in the system records that anything changed. The
on-call question "did quality move because of the prompt change last
Tuesday?" is unanswerable unless every LLM call row says WHICH prompt
produced it.

The fix is the smallest honest one (§3-7): a registry where each
surface's prompt TEMPLATE registers itself and gets a content-derived
version — the first 12 hex chars of the template's sha256. Properties
that matter:

  - The version is derived, never hand-bumped: editing the template
    text IS the version bump, forgetting to bump is impossible (the
    same move as P2's idempotent-by-checksum ingest).
  - What is versioned is what gets DEPLOYED — the template/system text,
    not the rendered prompt (narration, memory and retrieval vary per
    call; the template changes per release).
  - `telemetry.record` stamps the version onto each `llm_calls` row, so
    an output row is traceable to (model, prompt_version) — the pair a
    quality regression bisects over. /ops/llm shows the versions seen
    today per surface, next to the registry's current ones: a mismatch
    mid-day means a deploy happened; two versions on one surface today
    means it happened during traffic.

Honest scope (the P7-D3 precedent): enrich + chat register this walk —
the two user-facing surfaces. Dispute/judge templates stay unversioned
(prompt_version=None, unknown-not-fake) until their walk.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class PromptSpec:
    name: str
    template: str
    version: str


_REGISTRY: dict[str, PromptSpec] = {}


def _derive_version(template: str) -> str:
    return hashlib.sha256(template.encode("utf-8")).hexdigest()[:12]


def register(name: str, template: str) -> PromptSpec:
    """Register a surface's prompt template. Re-registering the same
    name with the same text is a no-op (modules may be re-imported);
    with DIFFERENT text it raises — two live versions of one surface's
    prompt in one process is a bug, not a feature."""
    spec = PromptSpec(name=name, template=template, version=_derive_version(template))
    existing = _REGISTRY.get(name)
    if existing is not None and existing.version != spec.version:
        raise ValueError(
            f"prompt {name!r} already registered with version {existing.version}; "
            f"refusing to shadow it with {spec.version}"
        )
    _REGISTRY[name] = spec
    return spec


def get(name: str) -> PromptSpec:
    return _REGISTRY[name]


def active_versions() -> dict[str, str]:
    """name -> version for every registered prompt — what /ops/llm
    shows as 'currently deployed'."""
    return {name: spec.version for name, spec in sorted(_REGISTRY.items())}
