"""Phase 4 candidate mining (walk 147): prod failures -> review queue -> human
promote -> mined case in a NEW dataset version. Automation proposes, a human
disposes; old runs stay pinned to the exact cases they graded."""

import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from evalops.cli import main
from evalops.datasets import register
from evalops.db import Case, Candidate, Dataset, get_engine, session_scope
from evalops.mining import (
    CandidateBatchIn,
    add_candidates,
    promote,
    reject,
)
from evalops.schemas import CaseIn, DatasetIn

MEM = "sqlite+pysqlite:///:memory:"


def _batch(inputs, source="prod"):
    return CandidateBatchIn.model_validate(
        {"source": source, "candidates": [{"input": i, "output": "prod-said-this"} for i in inputs]}
    )


def test_candidate_schema_rejects_typo_and_empty():
    with pytest.raises(ValidationError):
        CandidateBatchIn.model_validate({"candidates": [{"inptu": "x"}]})
    with pytest.raises(ValidationError):
        CandidateBatchIn.model_validate({"candidates": []})


def test_add_is_checksum_idempotent():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        added, skipped = add_candidates(session, _batch(["a", "b"]))
        assert (added, skipped) == (2, 0)
        # same failure reported again (and one new)
        added, skipped = add_candidates(session, _batch(["b", "c"]))
        assert (added, skipped) == (1, 1)
        assert len(session.execute(select(Candidate)).scalars().all()) == 3


def test_promote_creates_new_version_old_version_untouched():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        seed = DatasetIn(name="ds", cases=[CaseIn(key="k1", input="x", expected="y")])
        v1, _ = register(session, seed)
        add_candidates(session, _batch(["weird prod input"]))
        cand_id = session.execute(select(Candidate)).scalar_one().id

        v2, case_key = promote(session, cand_id, "ds", expected="z")
        assert v2.version == 2 and case_key == f"mined-{cand_id}"

        v1_cases = session.execute(select(Case).where(Case.dataset_id == v1.id)).scalars().all()
        v2_cases = session.execute(select(Case).where(Case.dataset_id == v2.id)).scalars().all()
        assert len(v1_cases) == 1  # old run's ground stays intact
        assert len(v2_cases) == 2
        mined = [c for c in v2_cases if c.case_key == case_key][0]
        assert mined.provenance == "mined"
        meta = json.loads(mined.meta_json)
        assert meta["source"] == "prod" and meta["prod_output"] == "prod-said-this"

        cand = session.get(Candidate, cand_id)
        assert cand.status == "promoted" and cand.dataset_name == "ds"


def test_promote_into_nonexistent_dataset_starts_v1():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        add_candidates(session, _batch(["solo"]))
        cand_id = session.execute(select(Candidate)).scalar_one().id
        row, _ = promote(session, cand_id, "fresh-ds", expected="e")
        assert row.version == 1


def test_promote_twice_refused_and_reject_flow():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        add_candidates(session, _batch(["p1", "p2"]))
        ids = [c.id for c in session.execute(select(Candidate).order_by(Candidate.id)).scalars().all()]
        promote(session, ids[0], "ds", expected="e")
        with pytest.raises(ValueError, match="already promoted"):
            promote(session, ids[0], "ds", expected="e")
        rej = reject(session, ids[1], "not reproducible")
        assert rej.status == "rejected" and "not reproducible" in rej.note
        with pytest.raises(ValueError, match="already rejected"):
            promote(session, ids[1], "ds")


def test_promote_colliding_key_fails_loudly():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        register(session, DatasetIn(name="ds", cases=[CaseIn(key="k1", input="x")]))
        add_candidates(session, _batch(["dup-key-input"]))
        cand_id = session.execute(select(Candidate)).scalar_one().id
        with pytest.raises(ValidationError, match="duplicate case key"):
            promote(session, cand_id, "ds", key="k1")


def test_export_round_trip_is_checksum_identical(tmp_path):
    """Export then re-register must be a NO-OP (same version, created=False) —
    checksum identity proves the export is byte-faithful to what was graded."""
    from evalops.datasets import load_file
    from evalops.mining import export_dataset

    engine = get_engine(MEM)
    with session_scope(engine) as session:
        register(session, DatasetIn(name="ds", cases=[CaseIn(key="k1", input={"a": 1}, expected=[1, 2])]))
        add_candidates(session, _batch(["mined input"]))
        cand_id = session.execute(select(Candidate)).scalar_one().id
        v2, _ = promote(session, cand_id, "ds", expected="e")

        payload = export_dataset(session, "ds")  # latest = v2
        f = tmp_path / "exported.json"
        f.write_text(json.dumps(payload), encoding="utf-8")
        row, created = register(session, load_file(f))
        assert created is False and row.version == v2.version

        with pytest.raises(ValueError, match="no dataset"):
            export_dataset(session, "ds", version=99)


def test_cli_full_mining_loop(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'mine.db'}"
    cfile = tmp_path / "cands.json"
    cfile.write_text(json.dumps({
        "source": "prod-2026-12-01",
        "candidates": [{"input": "PAYU rent payment", "output": "food", "note": "user flagged wrong category"}],
    }), encoding="utf-8")

    assert main(["--db", db_url, "candidates", "add", str(cfile)]) == 0
    assert main(["--db", db_url, "candidates", "list", "--status", "pending"]) == 0
    out = capsys.readouterr().out
    assert "added=1" in out and "PAYU" in out

    assert main(["--db", db_url, "candidates", "promote", "1", "--dataset", "smoke", "--expected", '"other"']) == 0
    out = capsys.readouterr().out
    assert "smoke v1" in out and "provenance=mined" in out

    engine = get_engine(db_url)
    with session_scope(engine) as session:
        case = session.execute(select(Case)).scalar_one()
        assert case.provenance == "mined"
        assert json.loads(case.expected_json) == "other"
        ds = session.execute(select(Dataset)).scalar_one()
        assert ds.name == "smoke"
