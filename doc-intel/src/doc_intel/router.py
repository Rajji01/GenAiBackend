"""Routing: AUTO_APPROVED vs IN_REVIEW (P-V design decision #5).

Pure code — no model involvement. A document auto-approves only when:
  - every REQUIRED field exists, has a value, and its confidence clears the
    field's floor (confidence None cannot clear any floor — unjudgeable means
    review, never a free pass), and
  - no surviving field is FLAGGED (a fabricated-evidence row goes to review
    even if its capped confidence happens to clear a low floor), and
  - every rule validator passes (rules catch what confidence misses: an
    arithmetic error can arrive with 0.99 confidence).

Anything else -> IN_REVIEW with the EXACT failure list stored on the document
(`review_reasons`, JSON) — the reviewer sees why, named, not "low quality".

Floors are config here and PROVEN by EvalOps goldens at P6: confidence is not
a calibrated probability, so a floor nobody measured is a vendor default in
disguise.

Non-required fields never block auto-approval: blocking on nice-to-haves
teaches operators to stop requesting them (incentive design again).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable, Sequence

from sqlalchemy.orm import Session

from . import db


@dataclass(frozen=True)
class FieldSpec:
    name: str
    required: bool = True
    floor: float = 0.7  # proven by goldens at P6; a guess until then, and said so


# A rule sees ALL extracted fields and returns a named failure or None.
RuleFn = Callable[[dict[str, db.ExtractedField]], str | None]


def route_document(
    session: Session,
    doc: db.Document,
    specs: Sequence[FieldSpec],
    rules: Sequence[RuleFn] = (),
) -> db.Document:
    if doc.status != db.EXTRACTED:
        raise ValueError(f"doc {doc.id} is {doc.status}; routing runs only from EXTRACTED")

    fields = {f.name: f for f in db.list_fields(session, doc.id)}
    failures: list[str] = []

    for spec in specs:
        row = fields.get(spec.name)
        if row is None or row.value is None:
            if spec.required:
                failures.append(f"missing:{spec.name}")
            continue
        if row.flagged_reason is not None:
            # a flagged row is reviewed regardless of its number
            failures.append(f"flagged:{spec.name}:{row.flagged_reason}")
            continue
        if not spec.required:
            continue
        if row.confidence is None:
            failures.append(f"no_confidence:{spec.name}")
        elif row.confidence < spec.floor:
            failures.append(f"below_floor:{spec.name}:{row.confidence}<{spec.floor}")

    for rule in rules:
        reason = rule(fields)
        if reason is not None:
            failures.append(f"rule:{reason}")

    if failures:
        doc.review_reasons = json.dumps(failures)
        db.advance(session, doc, db.IN_REVIEW)
    else:
        doc.review_reasons = None
        db.advance(session, doc, db.AUTO_APPROVED)
    return doc


def review_reasons(doc: db.Document) -> list[str]:
    return json.loads(doc.review_reasons) if doc.review_reasons else []


# ------------------------------------------------------------ example rules
# Rules RECOMPUTE, they never trust: an arithmetic error ships with high
# confidence precisely because the model never did the arithmetic.

def totals_rule(total_field: str, part_fields: Sequence[str], tolerance: float = 0.01) -> RuleFn:
    """total must equal the sum of its parts (all values parseable as numbers)."""

    def _rule(fields: dict[str, db.ExtractedField]) -> str | None:
        try:
            total = float(fields[total_field].value)  # type: ignore[arg-type]
            parts = [float(fields[p].value) for p in part_fields]  # type: ignore[arg-type]
        except (KeyError, TypeError, ValueError):
            return None  # missing/unparseable is the floor checks' job, not arithmetic's
        if abs(total - sum(parts)) > tolerance:
            return f"totals_mismatch:{total_field}={total}!=sum({sum(parts)})"
        return None

    return _rule
