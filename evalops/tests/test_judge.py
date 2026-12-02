"""Judge seam + calibration run + CLI (walk 145). The product rule under test:
a judge gets gating power ONLY through a stored, passing calibration — errors,
non-bool returns and thin label sets all refuse, fail-closed."""

import json

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from evalops.cli import main
from evalops.db import JudgeCalibration, get_engine, session_scope
from evalops.judge import LabelIn, LabelsIn, calibration_verdict, run_calibration

MEM = "sqlite+pysqlite:///:memory:"


def _labels(pairs):
    """pairs = [(output, human_bool)] -> LabelIn list; judge input irrelevant here."""
    return [LabelIn(input="x", output=o, human=h) for o, h in pairs]


def test_labels_schema_rejects_typo_field():
    with pytest.raises(ValidationError):
        LabelsIn.model_validate({"labels": [{"input": "a", "output": "b", "humann": True}]})


def test_labels_schema_rejects_empty():
    with pytest.raises(ValidationError):
        LabelsIn.model_validate({"labels": []})


def test_run_calibration_perfect_agreement():
    labels = _labels([("good", True), ("", False), ("fine", True)])
    result = run_calibration(lambda i, o: bool(o), labels)
    assert result.total == 3 and result.judged == 3 and result.errors == {}
    assert result.report.agreement_rate == 1.0


def test_exploding_label_recorded_excluded_not_faked():
    def judge(i, o):
        if o == "boom":
            raise RuntimeError("provider down")
        return bool(o)

    labels = _labels([("good", True), ("boom", True), ("", False)])
    result = run_calibration(judge, labels)
    assert result.judged == 2
    assert result.errors == {"RuntimeError": 1}
    # the exploded label is not counted as agree OR disagree
    assert result.report.n == 2 and result.report.agreement_rate == 1.0


def test_non_bool_return_is_an_error_not_truthy():
    result = run_calibration(lambda i, o: "yes", _labels([("good", True)]))
    assert result.judged == 0
    assert result.errors == {"non_bool:str": 1}
    assert result.report is None


def test_verdict_refuses_on_any_judge_error():
    def judge(i, o):
        if o == "boom":
            raise ValueError("bad input")
        return True

    labels = _labels([("boom", True)] + [("good", True)] * 40)
    result = run_calibration(judge, labels)
    allowed, reason = calibration_verdict(result)
    assert not allowed and "errored on 1/41" in reason


def test_verdict_delegates_to_can_gate_thresholds():
    # perfect agreement but only 5 labels -> can_gate refuses
    result = run_calibration(lambda i, o: bool(o), _labels([("good", True)] * 5))
    allowed, reason = calibration_verdict(result)
    assert not allowed and "needs >= 30" in reason
    # 30 labels, perfect agreement -> allowed
    result = run_calibration(lambda i, o: bool(o), _labels([("good", True)] * 20 + [("", False)] * 10))
    allowed, reason = calibration_verdict(result)
    assert allowed and "calibrated" in reason


def _write_judge(tmp_path, body):
    p = tmp_path / "j.py"
    p.write_text(body, encoding="utf-8")
    return p


def test_cli_calibrate_refuses_thin_labels_exit_1(tmp_path, capsys):
    judge_py = _write_judge(tmp_path, "def j(i, o):\n    return bool(o)\n")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"labels": [{"input": "a", "output": "b", "human": True}] * 3}), encoding="utf-8")
    rc = main(["--db", MEM, "judge", "calibrate", str(labels), "--judge", f"{judge_py}:j", "--name", "demo"])
    out = capsys.readouterr().out
    assert rc == 1 and "CANNOT GATE" in out


def test_cli_calibrate_pass_persists_and_lists(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'cal.db'}"
    judge_py = _write_judge(tmp_path, "def j(i, o):\n    return o == 'ok'\n")
    rows = [{"input": "a", "output": "ok", "human": True}] * 25 + [{"input": "a", "output": "no", "human": False}] * 10
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"labels": rows}), encoding="utf-8")

    rc = main(["--db", db_url, "judge", "calibrate", str(labels), "--judge", f"{judge_py}:j", "--name", "pii-judge"])
    out = capsys.readouterr().out
    assert rc == 0 and "CAN GATE" in out

    engine = get_engine(db_url)
    with session_scope(engine) as session:
        row = session.execute(select(JudgeCalibration)).scalar_one()
        assert row.judge_name == "pii-judge" and row.can_gate is True
        assert row.n_labels == 35 and row.agreement_rate == 1.0

    rc = main(["--db", db_url, "judge", "list"])
    out = capsys.readouterr().out
    assert rc == 0 and "pii-judge" in out and "YES" in out


def test_cli_calibrate_stores_refusal_too(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'ref.db'}"
    judge_py = _write_judge(tmp_path, "def j(i, o):\n    raise RuntimeError('dead provider')\n")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"labels": [{"input": "a", "output": "b", "human": True}] * 2}), encoding="utf-8")
    rc = main(["--db", db_url, "judge", "calibrate", str(labels), "--judge", f"{judge_py}:j", "--name", "broken"])
    assert rc == 1
    capsys.readouterr()
    engine = get_engine(db_url)
    with session_scope(engine) as session:
        row = session.execute(select(JudgeCalibration)).scalar_one()
        assert row.can_gate is False and row.agreement_rate is None and row.judged == 0
        assert "RuntimeError" in row.errors_json
