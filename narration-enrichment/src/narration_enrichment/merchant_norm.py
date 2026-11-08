"""
Merchant normalization — one payee, one identity (§3-14 Walk 9).

Walks 5/6 flagged it honestly: "merchant identity is the raw string, so two
spellings read as two payees." That split breaks the insights in a way users
actually see — "Swiggy" (2 charges) + "SWIGGY Ltd" (2 charges) is ONE
monthly subscription at 4 occurrences, but raw-string grouping shows two
sub-threshold payees and the recurring view misses it entirely. This module
closes that gap at READ time, with zero schema change.

`canonicalize()` builds the grouping KEY: casefold → punctuation to spaces →
whitespace collapse → strip trailing legal suffixes (ltd/pvt/inc/…). The
display name stays a real spelling the user has seen (the most frequent raw
variant), never the mangled key — keys are for grouping, not for showing.

Where it applies: insights.recurring_merchants merges the DB's per-raw-string
groups by canonical key in Python. The DB still does the heavy lifting
(rows → groups); Python merges the handful of groups that normalization
unites. One honest consequence: the recurrence FLOOR (>= N sightings) moves
from SQL HAVING to Python — it must be judged AFTER the merge, or two
2-sighting spellings of one 4-sighting payee would both be dropped before
they could be united. Documented here and in db.py's caller.

Honest limits (rule 3-6): this is TOKEN-level normalization, not entity
resolution — "NETFLIX India" and "Netflix" stay separate (different tokens),
as do genuine aliases ("Zomato" vs "Zomato Media"). The production upgrade is
a curated canonical-merchant map / MDM service (named in HLD.md H9), which is
its own system — deliberately not faked here with fuzzy matching that would
merge "HDFC" into "IDFC" one day.
"""

import re

# Trailing corporate furniture that changes the string but not the payee.
# TRAILING-only on purpose: "Co" inside a name ("Coffee Co Roasters") is
# only stripped at the end, and a name that IS only a suffix falls back.
_LEGAL_SUFFIXES = {
    "ltd", "limited", "pvt", "private", "inc", "incorporated",
    "llp", "llc", "co", "corp", "corporation",
}

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def canonicalize(merchant: str) -> str:
    """Grouping key for a merchant string. Case-, punctuation- and
    legal-suffix-insensitive; always non-empty for non-empty input."""
    text = _NON_ALNUM.sub(" ", merchant.casefold()).strip()
    tokens = text.split()
    kept = list(tokens)
    while kept and kept[-1] in _LEGAL_SUFFIXES:
        kept.pop()
    if kept:
        return " ".join(kept)
    # The whole name was suffix-shaped ("Co.", "Ltd") — better an exact-match
    # key than an empty one that would merge every such merchant together.
    return " ".join(tokens) if tokens else merchant.strip().casefold()


def display_name(variant_counts: dict[str, int]) -> str:
    """The spelling to SHOW for a merged group: the most frequent raw
    variant, ties broken alphabetically (deterministic across runs —
    a display name that flips between responses reads as a bug)."""
    if not variant_counts:
        raise ValueError("display_name: no variants")
    return sorted(variant_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
