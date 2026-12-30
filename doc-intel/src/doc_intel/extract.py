"""Schema-first extraction with code-verified evidence (P-V design decision #4).

The extractor (an LLM in production, a fixture in tests) only PROPOSES
`{name, value, evidence, confidence}` rows. CODE decides what survives:

- evidence present AND verbatim in the parsed text (case-insensitive)
  -> evidence_verified=True
- evidence present but NOT in the text -> the model fabricated its own
  evidence: the quote is DROPPED (a fake quote must never ship looking real),
  confidence capped at FABRICATED_CONFIDENCE_CAP, row flagged
- evidence missing -> logged-only, never punished (walk-136's asymmetric
  punishment: punishing absence teaches the model to always quote SOMETHING,
  the exact opposite incentive)
- field name not in the requested schema -> dropped (the model cannot mint
  surface area), logged
- confidence outside [0,1] -> clamped + flagged (a self-reported number is
  untrusted input, not arithmetic)

Extraction failure (junk JSON / schema violation / extractor crash) is a
STATE: EXTRACT_FAILED with the failure's class name — the retry lever the
status machine already permits.
"""

from __future__ import annotations

import logging
from typing import Callable, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from . import db

log = logging.getLogger(__name__)

FABRICATED_CONFIDENCE_CAP = 0.5

# Extractor seam: (parsed_text, wanted field names) -> raw JSON string.
# The LIVE extractor owns prompt building (incl. data-framing of parsed_text);
# this module never sees a provider SDK.
ExtractorFn = Callable[[str, Sequence[str]], str]


class ProposedField(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    value: str | None = None
    evidence: str | None = None
    confidence: float | None = None


class ExtractionReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: list[ProposedField]


def evidence_in_text(parsed_text: str, evidence: str) -> bool:
    return evidence.strip().casefold() in parsed_text.casefold()


_EXTRACTABLE_FROM = (db.PARSED, db.EXTRACT_FAILED)


def extract_document(
    session: Session,
    doc: db.Document,
    extractor: ExtractorFn,
    field_names: Sequence[str],
) -> db.Document:
    if doc.status not in _EXTRACTABLE_FROM:
        raise ValueError(
            f"doc {doc.id} is {doc.status}; extract runs only from {_EXTRACTABLE_FROM}"
        )
    if not doc.parsed_text:
        # custody violation — EXTRACT_FAILED, not a crash
        db.advance(session, doc, db.EXTRACT_FAILED, failure_reason="NoParsedText")
        return doc

    try:
        raw = extractor(doc.parsed_text, field_names)
        reply = ExtractionReply.model_validate_json(raw)
    except (ValidationError, Exception) as exc:  # class name only
        db.advance(session, doc, db.EXTRACT_FAILED, failure_reason=type(exc).__name__)
        return doc

    wanted = set(field_names)
    for pf in reply.fields:
        if pf.name not in wanted:
            log.warning("doc %s: extractor invented field %r - dropped", doc.id, pf.name)
            continue

        confidence = pf.confidence
        flagged: str | None = None

        if confidence is not None and not (0.0 <= confidence <= 1.0):
            confidence = min(max(confidence, 0.0), 1.0)
            flagged = "confidence_out_of_range"

        evidence = pf.evidence
        verified = False
        if evidence is not None:
            if evidence_in_text(doc.parsed_text, evidence):
                verified = True
            else:
                # fabricated: drop the quote, cap the confidence, flag the row
                log.warning("doc %s field %s: fabricated evidence dropped", doc.id, pf.name)
                evidence = None
                flagged = "fabricated_evidence"
                if confidence is None:
                    confidence = FABRICATED_CONFIDENCE_CAP
                else:
                    confidence = min(confidence, FABRICATED_CONFIDENCE_CAP)
        else:
            # missing evidence: logged, NEVER punished
            log.info("doc %s field %s: no evidence offered", doc.id, pf.name)

        db.upsert_field(
            session,
            doc.id,
            pf.name,
            value=pf.value,
            evidence=evidence,
            confidence=confidence,
            evidence_verified=verified,
            flagged_reason=flagged,
        )

    db.advance(session, doc, db.EXTRACTED)
    return doc
