"""Phase 6 thin UI (walk 149): the static report. The rules under test: every
section renders from real rows, an EMPTY DB renders honestly (no crash, named
empty states), and hostile DB strings are escaped — data must never become
markup in a file people open in browsers."""

import json

from sqlalchemy import select

from evalops.cli import main
from evalops.datasets import register
from evalops.db import Candidate, get_engine, session_scope
from evalops.judge import LabelIn, calibration_verdict, run_calibration
from evalops.mining import CandidateBatchIn, add_candidates
from evalops.report import build_report
from evalops.runner import run_dataset
from evalops.schemas import CaseIn, DatasetIn

MEM = "sqlite+pysqlite:///:memory:"


def test_empty_db_renders_honest_empty_states():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        html = build_report(session)
    assert "no datasets registered yet" in html
    assert "no runs yet" in html
    assert "no calibrations yet" in html
    assert "queue empty" in html
    assert html.startswith("<!doctype html>")


def test_populated_report_shows_all_sections():
    from evalops.db import JudgeCalibration

    engine = get_engine(MEM)
    with session_scope(engine) as session:
        row, _ = register(session, DatasetIn(name="pii-golden", cases=[CaseIn(key="k1", input="x", expected="x")]))
        run_dataset(session, row, lambda i: i, "bridge.py:pii_task", ["exact"])
        result = run_calibration(lambda i, o: True, [LabelIn(input="a", output="b", human=True)] * 30)
        allowed, reason = calibration_verdict(result)
        session.add(JudgeCalibration(
            judge_name="pii-judge", judge_spec="j.py:j", n_labels=30, judged=30, errors_json="{}",
            agreement_rate=result.report.agreement_rate, kappa=result.report.kappa,
            tp=result.report.tp, tn=result.report.tn, fp=result.report.fp, fn=result.report.fn,
            can_gate=allowed, reason=reason,
        ))
        add_candidates(session, CandidateBatchIn.model_validate(
            {"source": "prod", "candidates": [{"input": "weird txn", "output": "food"}]}
        ))
        html = build_report(session)

    assert "pii-golden" in html and "v1" in html
    assert "bridge.py:pii_task" in html
    assert "CAN GATE" in html and "pii-judge" in html
    assert "weird txn" in html  # pending candidate visible


def test_hostile_strings_are_escaped_never_markup():
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        evil = '<script>alert(1)</script>'
        row, _ = register(session, DatasetIn(name=f"ds-{evil}", cases=[CaseIn(key="k", input=evil, expected="x")]))
        run_dataset(session, row, lambda i: i, f"task-{evil}", ["exact"])
        session.add(Candidate(checksum="c1", input_json=json.dumps(evil), source=evil, note=evil))
        session.flush()
        html = build_report(session)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_cli_report_writes_file(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'r.db'}"
    out = tmp_path / "report.html"
    rc = main(["--db", db_url, "report", "--out", str(out)])
    assert rc == 0 and out.exists()
    assert "EvalOps report" in out.read_text(encoding="utf-8")
