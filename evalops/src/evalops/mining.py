"""Candidate mining (Phase 4): production failures become eval cases — THROUGH A
HUMAN, never automatically. Wedge #1 ("close the loop") with the same posture as
wedge #2's can_gate: automation PROPOSES, a human DISPOSES.

Flow: prod failures land in a review queue (`candidates add`, checksum-idempotent
so the same failure flooding in twice queues once) → a human reviews and either
`promote`s one into a dataset (new VERSION via the normal checksum registry —
old runs keep pointing at exactly what they graded; the case carries
provenance='mined', the column that has waited since day 1) or `reject`s it.
A rejected candidate stays stored: "we saw it and said no" is evidence too."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from evalops.datasets import register
from evalops.db import Candidate, Case, Dataset
from evalops.schemas import CaseIn, DatasetIn


class CandidateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: Any
    output: Any = None  # what production answered — reviewer context, never auto-trusted as expected
    note: str = ""


class CandidateBatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = ""  # where these came from, e.g. "prod-feedback-2026-12-01"
    candidates: list[CandidateIn] = Field(min_length=1)


def load_candidates_file(path: str | Path) -> CandidateBatchIn:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # BOM-tolerant
    return CandidateBatchIn.model_validate(raw)


def candidate_checksum(case_input: Any) -> str:
    payload = json.dumps(case_input, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def add_candidates(session: Session, batch: CandidateBatchIn) -> tuple[int, int]:
    """Returns (added, skipped_duplicates). Identity = input checksum: the same
    prod failure reported twice queues once (idempotent-by-checksum, again)."""
    added = 0
    skipped = 0
    for cand in batch.candidates:
        checksum = candidate_checksum(cand.input)
        existing = session.execute(
            select(Candidate).where(Candidate.checksum == checksum)
        ).scalar_one_or_none()
        if existing is not None:
            skipped += 1
            continue
        session.add(
            Candidate(
                checksum=checksum,
                input_json=json.dumps(cand.input, ensure_ascii=False),
                output_json=None if cand.output is None else json.dumps(cand.output, ensure_ascii=False),
                source=batch.source,
                note=cand.note,
            )
        )
        added += 1
    session.flush()
    return added, skipped


def _require_pending(session: Session, candidate_id: int) -> Candidate:
    cand = session.get(Candidate, candidate_id)
    if cand is None:
        raise ValueError(f"no candidate with id {candidate_id}")
    if cand.status != "pending":
        raise ValueError(f"candidate {candidate_id} is already {cand.status}")
    return cand


def promote(
    session: Session,
    candidate_id: int,
    dataset_name: str,
    expected: Any | None = None,
    key: str | None = None,
) -> tuple[Dataset, str]:
    """Promote a pending candidate into `dataset_name` as a mined case. Builds
    the latest version's cases + the new one and registers through the normal
    checksum path — so promotion IS an edit, and an edit is a NEW version
    (frozen decision #2); every old run stays pinned to its exact cases."""
    cand = _require_pending(session, candidate_id)
    case_key = key or f"mined-{candidate_id}"

    latest = session.execute(
        select(Dataset).where(Dataset.name == dataset_name).order_by(Dataset.version.desc()).limit(1)
    ).scalar_one_or_none()

    cases: list[CaseIn] = []
    if latest is not None:
        rows = session.execute(
            select(Case).where(Case.dataset_id == latest.id).order_by(Case.id)
        ).scalars().all()
        cases = [
            CaseIn(
                key=r.case_key,
                input=json.loads(r.input_json),
                expected=None if r.expected_json is None else json.loads(r.expected_json),
                provenance=r.provenance,
                meta=json.loads(r.meta_json),
            )
            for r in rows
        ]

    meta: dict[str, Any] = {}
    if cand.source:
        meta["source"] = cand.source
    if cand.note:
        meta["note"] = cand.note
    if cand.output_json is not None:
        meta["prod_output"] = json.loads(cand.output_json)  # what prod said, kept for the story

    cases.append(
        CaseIn(key=case_key, input=json.loads(cand.input_json), expected=expected, provenance="mined", meta=meta)
    )

    # DatasetIn re-validates everything — a colliding case key fails loudly here
    row, _created = register(session, DatasetIn(name=dataset_name, cases=cases))

    cand.status = "promoted"
    cand.dataset_name = dataset_name
    cand.promoted_case_key = case_key
    session.flush()
    return row, case_key


def export_dataset(session: Session, name: str, version: int | None = None) -> dict[str, Any]:
    """Export a registered dataset version (latest by default) back to the JSON
    file shape — so a promoted golden can be committed to the repo and gated
    against in CI. Round-trip fidelity is checksum-proven: exporting and
    re-registering the file must be a no-op (same version, created=False)."""
    q = select(Dataset).where(Dataset.name == name)
    q = q.where(Dataset.version == version) if version is not None else q.order_by(Dataset.version.desc()).limit(1)
    row = session.execute(q).scalar_one_or_none()
    if row is None:
        raise ValueError(f"no dataset {name!r}" + (f" v{version}" if version is not None else ""))
    rows = session.execute(select(Case).where(Case.dataset_id == row.id).order_by(Case.id)).scalars().all()
    return {
        "name": row.name,
        "cases": [
            {
                "key": r.case_key,
                "input": json.loads(r.input_json),
                "expected": None if r.expected_json is None else json.loads(r.expected_json),
                "provenance": r.provenance,
                "meta": json.loads(r.meta_json),
            }
            for r in rows
        ],
    }


def reject(session: Session, candidate_id: int, reason: str = "") -> Candidate:
    cand = _require_pending(session, candidate_id)
    cand.status = "rejected"
    if reason:
        cand.note = (cand.note + " | " if cand.note else "") + f"rejected: {reason}"
    session.flush()
    return cand
