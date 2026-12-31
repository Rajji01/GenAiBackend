"""Walk 193 — trajectory eval: code-graded metrics over stored trails.

Pins: (1) clean run = gate PASS with honest capability numbers; (2) a dangling
checkpoint (NULL observation on a DONE run) fails the gate; (3) no report =
citation_yield None, never fake 0.0; (4) aggregate names the failed run and the
CLI --gate exits 1 on it.
"""

import json
from datetime import datetime

from sqlalchemy.orm import Session

from deep_research.cli import main as cli_main
from deep_research.db import (
    AgentStep,
    PlanTaskRow,
    Report,
    ResearchRun,
    create_run,
    get_engine,
    save_source,
    session_scope,
)
from deep_research.trajectory import aggregate, grade_run


def _finished_run(engine, *, dangling_step=False, with_report=True, unverified=False):
    """Build a minimal complete trail directly (the grader reads rows, not code paths)."""
    with session_scope(engine) as s:
        run = create_run(s, "q?", 6, 5)
        run.status = "done"
        run.finished_at = datetime(2027, 1, 1)
        run.llm_calls_used = 3
        run.fetches_used = 1
        src, _ = save_source(s, run.id, "https://a.example", "the fact is 42 exactly")
        task = PlanTaskRow(run_id=run.id, task_index=0, role="searcher",
                           brief="find it", step_budget=3, status="done")
        s.add(task)
        s.flush()
        s.add(AgentStep(task_id=task.id, step_index=0,
                        action_json=json.dumps({"action": "web_search"}),
                        observation_json=None if dangling_step else json.dumps({"ok": True})))
        s.add(AgentStep(task_id=task.id, step_index=1,
                        action_json=json.dumps({"action": "finish_task"}),
                        observation_json=json.dumps({"ok": True, "finished": True})))
        if with_report:
            claims = [
                {"text": "it is 42",
                 "citations": [{"source_id": src.id, "quote": "the fact is 42"}],
                 "unverified": False},
            ]
            if unverified:
                claims.append({"text": "it is 43", "citations": [], "unverified": True})
            s.add(Report(run_id=run.id, draft_json="{}",
                         verified_json=json.dumps(
                             {"summary": "s", "claims": claims, "dropped_citations": 1}),
                         critic_json=json.dumps(
                             {"verdicts": [], "conflicts": [], "dropped_conflicts": 0,
                              "conflict_scan": "done"})))
        return run.id


def test_clean_run_gates_pass_with_honest_metrics():
    engine = get_engine("sqlite:///:memory:")
    rid = _finished_run(engine, unverified=True)
    with Session(engine) as s:
        g = grade_run(s, rid)
    assert g["gate"] == "pass"
    assert all(v == "pass" for v in g["checks"].values())
    # 1 supported of 2 claims — yield and unverified_rate are honest halves.
    assert g["metrics"]["citation_yield"] == 0.5
    assert g["metrics"]["unverified_rate"] == 0.5
    assert g["metrics"]["dropped_citations"] == 1
    assert g["metrics"]["source_utilization"] == 1.0
    assert g["metrics"]["conflict_scan"] == "done"


def test_dangling_checkpoint_on_done_run_fails_gate():
    engine = get_engine("sqlite:///:memory:")
    rid = _finished_run(engine, dangling_step=True)
    with Session(engine) as s:
        g = grade_run(s, rid)
    assert g["checks"]["checkpoint_complete"] == "fail"
    assert g["gate"] == "fail"


def test_no_report_yield_is_none_never_fake_zero():
    engine = get_engine("sqlite:///:memory:")
    rid = _finished_run(engine, with_report=False)
    with Session(engine) as s:
        g = grade_run(s, rid)
    assert g["metrics"]["citation_yield"] is None
    assert g["metrics"]["unverified_rate"] is None
    # structure is still judged — absence of a report is not a structural FAIL
    # (the no-evidence degrade ships a report; a missing ROW means synth never ran).
    assert g["checks"]["finished_clean"] == "pass"


def test_aggregate_names_failures_and_cli_gate_exits_1(tmp_path):
    url = f"sqlite:///{tmp_path / 'traj.db'}"
    engine = get_engine(url)
    good = _finished_run(engine)
    bad = _finished_run(engine, dangling_step=True)
    with Session(engine) as s:
        graded = [grade_run(s, good), grade_run(s, bad)]
    summary = aggregate(graded)
    assert summary["gate"] == "fail"
    assert summary["failed_runs"] == [bad]
    assert cli_main(["--db", url, "grade", "--gate"]) == 1
    assert cli_main(["--db", url, "grade", str(good), "--gate"]) == 0
