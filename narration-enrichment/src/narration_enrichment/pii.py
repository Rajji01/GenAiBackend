"""
PII redaction guardrail — strip identifiers out of a narration BEFORE it reaches
the LLM, the embeddings, the database, or the logs.

Why this matters here: a bank narration can carry a card/account number, a UPI
VPA, an email, a phone, a PAN. None of those are needed to classify the
merchant/category — but if they flow to a third-party LLM, get embedded, or land
in a persisted row, that's a data-exposure incident. The project already keeps
PII out of INFO logs (an early rule); this closes the other doors: the model,
the vector store, and the DB see only redacted text.

Composes with walk-1's `normalize_narration`: normalize first (collapse the
junk), then redact (mask the identifiers). A redacted narration also makes the
semantic cache *better* — two statements that differ only by account number now
collapse to the same key.

HONESTY (§3-6): this is best-effort REGEX redaction, not a compliance
guarantee. A real deployment layers a vetted PII/DLP library (e.g. Presidio) and
tunes per locale. The patterns here cover the common Indian-fintech shapes and
are ordered so the specific ones win before the greedy digit-run catch-all.
"""

import re

# Order matters — the first pattern to claim a span wins (sequential replace),
# so specific/structured identifiers run before the greedy long-digit catch-all.
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    # UPI VPA: name@handle where the handle is a known PSP (no dot → not caught by EMAIL).
    ("UPI", re.compile(r"\b[\w.-]{2,}@(?:ok\w+|ybl|paytm|upi|apl|ibl|axl|yapl)\b", re.I)),
    ("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    # Card: 13–19 digits, optionally grouped by spaces/dashes.
    ("CARD", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    # Indian mobile: optional +91/91, then 10 digits starting 6–9.
    ("PHONE", re.compile(r"\b(?:\+?91[-\s]?)?[6-9]\d{9}\b")),
    # Account/IBAN-ish: a bare run of 9–18 digits (after cards/phones are gone).
    ("ACCT", re.compile(r"\b\d{9,18}\b")),
]


def redact(text: str) -> tuple[str, list[str]]:
    """Return (redacted_text, tags_found). `tags_found` lists the KINDS matched
    (e.g. ['CARD', 'EMAIL']) for metadata logging — never the values. Idempotent:
    re-running on already-redacted text is a no-op (placeholders carry no PII)."""
    if not text:
        return text, []
    found: list[str] = []
    for tag, pattern in _PATTERNS:
        placeholder = f"[REDACTED_{tag}]"

        def _sub(_m, _tag=tag, _ph=placeholder):
            found.append(_tag)
            return _ph

        text = pattern.sub(_sub, text)
    return text, found
