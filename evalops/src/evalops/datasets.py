"""Dataset registry: identity = content checksum (frozen decision #2).
Same JSON twice -> same version, zero new rows. Edit one case -> new version;
old runs keep pointing at the exact cases they graded."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from evalops.db import Case, Dataset
from evalops.schemas import DatasetIn


def canonical_checksum(dataset: DatasetIn) -> str:
    payload = json.dumps(dataset.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_file(path: str | Path) -> DatasetIn:
    # utf-8-sig: a BOM'd golden set (Windows editors/PowerShell) must register, not crash
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return DatasetIn.model_validate(raw)


def register(session: Session, dataset: DatasetIn) -> tuple[Dataset, bool]:
    """Returns (row, created). Checksum-idempotent."""
    checksum = canonical_checksum(dataset)
    existing = session.execute(
        select(Dataset).where(Dataset.name == dataset.name, Dataset.checksum == checksum)
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False

    latest = session.execute(
        select(func.max(Dataset.version)).where(Dataset.name == dataset.name)
    ).scalar_one()
    row = Dataset(name=dataset.name, version=(latest or 0) + 1, checksum=checksum)
    session.add(row)
    session.flush()
    for case in dataset.cases:
        session.add(
            Case(
                dataset_id=row.id,
                case_key=case.key,
                input_json=json.dumps(case.input, ensure_ascii=False),
                expected_json=None if case.expected is None else json.dumps(case.expected, ensure_ascii=False),
                provenance=case.provenance,
                meta_json=json.dumps(case.meta, ensure_ascii=False),
            )
        )
    session.flush()
    return row, True
