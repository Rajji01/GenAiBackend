"""Walk 146: a judge enters the GATE only through its latest stored CAN-GATE
calibration — checked BEFORE any task spend. In plain runs a judge may score
freely (scoring is observation; gating is power)."""

import json

from evalops.cli import main
from evalops.datasets import load_file, register
from evalops.db import get_engine, session_scope
from evalops.runner import run_dataset

MEM = "sqlite+pysqlite:///:memory:"

DATASET = {
    "name": "judge-gate-smoke",
    "cases": [
        {"key": "a", "input": "swiggy order", "expected": "food"},
        {"key": "b", "input": "uber trip", "expected": "transport"},
    ],
}


def _seed_dataset(tmp_path):
    p = tmp_path / "ds.json"
    p.write_text(json.dumps(DATASET), encoding="utf-8")
    return p


def _task_file(tmp_path):
    p = tmp_path / "task.py"
    p.write_text(
        "def classify(text):\n"
        "    return 'food' if 'swiggy' in text else 'transport'\n",
        encoding="utf-8",
    )
    return p


def test_runner_judge_scores_recorded_and_meaned(tmp_path):
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        row, _ = register(session, load_file(_seed_dataset(tmp_path)))
        # judge approves only food answers -> 1 of 2 cases
        summary, outcomes = run_dataset(
            session, row, lambda i: "food" if "swiggy" in i else "transport", "t", ["exact"],
            judge=lambda i, o: o == "food", judge_name="foodie",
        )
    assert summary.means["judge:foodie"] == 0.5
    assert summary.means["exact"] == 1.0
    # judge rejection fails the case even though exact passed
    by_key = {oc.key: oc for oc in outcomes}
    assert by_key["a"].passed is True and by_key["b"].passed is False
    assert any("judge rejected" in r for r in by_key["b"].reasons)


def test_runner_judge_error_and_non_bool_are_errored_cases(tmp_path):
    engine = get_engine(MEM)
    with session_scope(engine) as session:
        row, _ = register(session, load_file(_seed_dataset(tmp_path)))

        def judge(i, o):
            if "swiggy" in i:
                raise RuntimeError("boom")
            return "yes"  # non-bool

        summary, outcomes = run_dataset(session, row, lambda i: i, "t", ["exact"],
                                        judge=judge, judge_name="flaky")
    errors = {oc.key: oc.error for oc in outcomes}
    assert errors["a"] == "judge:flaky:RuntimeError"
    assert errors["b"] == "judge:flaky:non_bool:str"
    assert summary.errored == 2


def _gate_config(tmp_path, judge_file, with_thresholds=True):
    cfg = {
        "dataset": str(_seed_dataset(tmp_path)),
        "task": f"{_task_file(tmp_path)}:classify",
        "scorers": ["exact"],
        "thresholds": {"pass_rate": 1.0, "mean.judge:smoke-judge": 1.0} if with_thresholds else {},
        "judge": {"spec": f"{judge_file}:j", "name": "smoke-judge"},
    }
    p = tmp_path / "gate.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_gate_refuses_uncalibrated_judge_before_any_task_spend(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'g.db'}"
    judge_py = tmp_path / "judge.py"
    marker = tmp_path / "task_ran.marker"
    judge_py.write_text("def j(i, o):\n    return True\n", encoding="utf-8")
    # task writes a marker file if it EVER runs
    task_py = tmp_path / "task.py"
    task_py.write_text(
        "import pathlib\n"
        f"def classify(text):\n"
        f"    pathlib.Path({str(marker)!r}).write_text('ran')\n"
        f"    return 'food'\n",
        encoding="utf-8",
    )
    cfg = _gate_config(tmp_path, judge_py)  # overwrites task.py path consistently
    rc = main(["--db", db_url, "gate", "--config", str(cfg)])
    out = capsys.readouterr().out
    assert rc == 1 and "has no stored calibration" in out
    assert not marker.exists(), "uncalibrated judge must refuse BEFORE the task runs"


def test_gate_runs_judge_after_stored_can_gate_calibration(tmp_path, capsys):
    db_url = f"sqlite:///{tmp_path / 'g2.db'}"
    judge_py = tmp_path / "judge.py"
    judge_py.write_text("def j(i, o):\n    return o in ('food', 'transport')\n", encoding="utf-8")
    # store a passing calibration for smoke-judge (35 labels, perfect agreement)
    rows = [{"input": "x", "output": "food", "human": True}] * 30 + [{"input": "x", "output": 7, "human": False}] * 5
    # judge j: output 7 -> False; 'food' -> True => perfect agreement
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"labels": rows}), encoding="utf-8")
    rc = main(["--db", db_url, "judge", "calibrate", str(labels),
               "--judge", f"{judge_py}:j", "--name", "smoke-judge"])
    assert rc == 0
    capsys.readouterr()

    cfg = _gate_config(tmp_path, judge_py)
    rc = main(["--db", db_url, "gate", "--config", str(cfg)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "calibrated to gate" in out
    assert "mean.judge:smoke-judge" in out and "GATE: PASS" in out


def test_bom_prefixed_json_files_load(tmp_path):
    """Live-caught (walk 146): PowerShell 5.1's Out-File utf8 writes a BOM and
    json.loads refuses it. Every JSON file EvalOps reads must be BOM-tolerant —
    Windows customers WILL hand us BOM'd goldens."""
    from evalops.judge import load_labels

    p = tmp_path / "bom_ds.json"
    p.write_bytes(b"\xef\xbb\xbf" + json.dumps(DATASET).encode("utf-8"))
    assert load_file(p).name == "judge-gate-smoke"

    lp = tmp_path / "bom_labels.json"
    lp.write_bytes(b"\xef\xbb\xbf" + json.dumps({"labels": [{"input": 1, "output": 2, "human": True}]}).encode("utf-8"))
    assert load_labels(lp).labels[0].human is True


def test_gate_latest_calibration_wins(tmp_path, capsys):
    """A judge that LOST calibration later must lose gating power with it."""
    db_url = f"sqlite:///{tmp_path / 'g3.db'}"
    judge_py = tmp_path / "judge.py"
    judge_py.write_text("def j(i, o):\n    return True\n", encoding="utf-8")
    good = [{"input": "x", "output": "food", "human": True}] * 30
    bad = [{"input": "x", "output": "food", "human": True}] * 2  # too few -> CANNOT GATE
    for i, rows in enumerate([good, bad]):
        labels = tmp_path / f"labels{i}.json"
        labels.write_text(json.dumps({"labels": rows}), encoding="utf-8")
        main(["--db", db_url, "judge", "calibrate", str(labels),
              "--judge", f"{judge_py}:j", "--name", "smoke-judge"])
    capsys.readouterr()

    cfg = _gate_config(tmp_path, judge_py)
    rc = main(["--db", db_url, "gate", "--config", str(cfg)])
    out = capsys.readouterr().out
    assert rc == 1 and "CANNOT GATE" in out
